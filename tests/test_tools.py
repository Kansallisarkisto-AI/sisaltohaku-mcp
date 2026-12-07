"""Smoke tests: the query builders on their own, then the tools through a real in-memory MCP client
against a fake Elasticsearch client that records the request bodies it receives."""

import re

import pytest
from elasticsearch import NotFoundError
from fastmcp import Client

import utils.es as es
from utils.es import keyword_clause, parse_keyword, year_overlap
from utils.tooling import UserError


# --- query builders ---------------------------------------------------------------------------


def test_alternatives_are_grouped_so_the_and_binds_correctly():
    query, _ = parse_keyword("lepros* reval*|reual*|revel*")
    assert query == "lepros* (reval*|reual*|revel*)"


def test_phrase_survives_untouched_and_fuzzy_skips_it():
    query, notes = parse_keyword('"de ecclesia" bref', fuzzy=1)
    assert query == '"de ecclesia" bref~1'
    assert notes == ["fuzzy is not applied to quoted phrases."]


def test_fuzzy_skips_prefixes_and_applies_inside_alternatives():
    assert parse_keyword("lepros* bref|breff", fuzzy=1)[0] == "lepros* (bref~1|breff~1)"


def test_short_prefix_is_rejected():
    with pytest.raises(UserError):
        parse_keyword("ma*")


def test_empty_keyword_is_rejected():
    with pytest.raises(UserError):
        keyword_clause("  |  ", ["x"])


def test_year_overlap_handles_unknown_end_year():
    clauses = year_overlap("s", "e", 1400, 1450)
    assert {"range": {"s": {"gt": 0}}} in clauses
    assert {"range": {"s": {"lte": 1450}}} in clauses
    ends = next(c for c in clauses if "bool" in c)["bool"]["should"]
    assert {"range": {"e": {"gte": 1400}}} in ends
    assert ends[1]["bool"]["must_not"] == [{"range": {"e": {"gt": 0}}}]  # no end year -> single year at start


def test_no_years_no_filters():
    assert year_overlap("s", "e", None, None) == []


# --- tools, through the MCP protocol ------------------------------------------------------------


class FakeES:
    def __init__(self):
        self.calls = []
        self.search_response = {"hits": {"total": {"value": 0, "relation": "eq"}, "hits": []}}
        self.docs = {}

    async def search(self, **kw):
        self.calls.append(("search", kw))
        return self.search_response

    async def get(self, index, id):
        self.calls.append(("get", {"index": index, "id": id}))
        if id not in self.docs:
            raise NotFoundError("not found", None, {})
        return {"_id": id, "_source": self.docs[id]}

    async def count(self, index):
        return {"count": 42}


@pytest.fixture
def fake(monkeypatch):
    f = FakeES()
    monkeypatch.setattr(es, "_client", f)
    import corpora

    corpora.load_all()
    return f


async def call(name, **args):
    from server import mcp

    async with Client(mcp) as c:
        result = await c.call_tool(name, args)
    return result.content[0].text


def df_hit(**over):
    src = {"df": "173", "dating_start_year": 1279, "dating_end_year": 0, "issuingplace": "", "issuingplacecountry": "", "language": "latina",
           "indexterm": "Piispat, Kirjeet", "transcript": "Decanus et capitulum Reuelie ... domus leprosorum Reuelie ..."}
    src.update(over)
    return {"_id": "x1", "_source": src, "highlight": {"transcript": ["domus «leprosorum» Reuelie"]}}


@pytest.mark.asyncio
async def test_every_corpus_registers_its_tools_and_nothing_else_is_registered(fake):
    """Tools follow one convention: <corpus>_search plus <corpus>_get_*. A new corpus needs no edit here."""
    from corpora import CORPORA
    from server import mcp

    async with Client(mcp) as c:
        names = {t.name for t in await c.list_tools()}
    for corpus in CORPORA:
        assert f"{corpus}_search" in names, f"{corpus} registers no {corpus}_search tool"
        assert any(n.startswith(f"{corpus}_get_") for n in names), f"{corpus} registers no {corpus}_get_* tool"
    from corpora import general_tool_names

    belongs = {n for n in names if any(n.startswith(f"{c}_") for c in CORPORA)} | general_tool_names()
    assert names == belongs, f"tools that belong to no corpus in corpora.py and are not declared by a general module: {sorted(names - belongs)}"


@pytest.mark.asyncio
async def test_df_search_schema_documents_its_parameters(fake):
    from server import mcp

    async with Client(mcp) as c:
        tool = next(t for t in await c.list_tools() if t.name == "df_search")
    props = tool.inputSchema["properties"]
    assert {"keyword", "language", "issuingplace", "country", "year_min", "year_max", "match_all", "fuzzy"} <= set(props)
    assert all("description" in p for p in props.values()), [k for k, p in props.items() if "description" not in p]


@pytest.mark.asyncio
async def test_df_search_builds_the_expected_query_and_renders_the_hit(fake):
    fake.search_response = {"hits": {"total": {"value": 1, "relation": "eq"}, "hits": [df_hit()]}}
    text = await call("df_search", keyword="lepros* reval*|reual*", year_min=1200, year_max=1300, language="latina", issuingplace="Åbo")
    body = fake.calls[0][1]
    q = body["query"]["bool"]
    assert q["must"][0]["simple_query_string"]["query"] == "lepros* (reval*|reual*)"
    assert q["must"][0]["simple_query_string"]["default_operator"] == "and"
    assert {"term": {"language.keyword": "latina"}} in q["filter"]
    assert body["track_total_hits"] is True and body["from_"] == 0 and body["size"] == 20
    assert "--- DF 173 ---" in text and "Dated: 1279" in text and "https://df.kansallisarkisto.fi/document/173" in text
    assert "«leprosorum»" in text
    assert "ISSUE only" in text  # the issuingplace note


@pytest.mark.asyncio
async def test_untranscribed_charter_is_marked(fake):
    fake.search_response = {"hits": {"total": {"value": 1, "relation": "eq"}, "hits": [{"_id": "x", "_source": {"df": "9", "transcript": ""}}]}}
    assert "catalogued, not transcribed" in await call("df_search", keyword="konung")


@pytest.mark.asyncio
async def test_empty_result_and_validation_messages(fake):
    assert "No Diplomatarium Fennicum results" in await call("df_search", keyword="zzzz")
    assert "Error: year_min (1500) is after year_max (1400)" in await call("df_search", keyword="x", year_min=1500, year_max=1400)
    assert "Error: a prefix needs" in await call("df_search", keyword="ab*")
    assert "cannot be paged to" in await call("df_search", keyword="x", offset=9990, limit=50)


@pytest.mark.asyncio
async def test_elasticsearch_failure_is_a_message_not_an_exception(fake, monkeypatch):
    async def boom(**kw):
        raise RuntimeError("secret internal detail at /var/lib/es")

    monkeypatch.setattr(fake, "search", boom)
    text = await call("df_search", keyword="konung")
    assert text.startswith("Error: the search failed") and "secret" not in text


@pytest.mark.asyncio
async def test_df_get_charter(fake):
    fake.search_response = {"hits": {"total": {"value": 1, "relation": "eq"}, "hits": [df_hit()]}}
    text = await call("df_get_charter", df_number=173)
    assert fake.calls[0][1]["query"]["bool"]["filter"] == [{"term": {"df.keyword": "173"}}]
    assert "Decanus et capitulum" in text
    fake.search_response = {"hits": {"total": {"value": 0, "relation": "eq"}, "hits": []}}
    assert "No charter with DF number 999" in await call("df_get_charter", df_number=999)


@pytest.mark.asyncio
async def test_tuomiokirjat_search_reports_a_floor_total(fake):
    hit = {"_id": "abc", "_source": {"teksti": "hevonen stulen", "aineistokokonaisuus": "Turun raastuvanoikeuden arkisto", "pääsarja": "Turun raastuvanoikeuden tuomiokirjat",
                                      "arkistoyksikkö": "Varsinaisten asioiden pöytäkirjat", "alkuvuosi": 1700, "loppuvuosi": 1701, "file_id": "0016", "url": "https://astia.narc.fi/x"}}
    fake.search_response = {"hits": {"total": {"value": 10000, "relation": "gte"}, "hits": [hit]}}
    text = await call("tuomiokirjat_search", keyword="hevonen", collection="Turun", year_min=1700)
    body = fake.calls[0][1]
    assert body["track_total_hits"] == 10000
    assert re.search(r"1[-–]1 of 10,000\+", text) and "total is a floor" in text  # either dash and "Astia: https://astia.narc.fi/x" in text
    assert "p. 16" in text


@pytest.mark.asyncio
async def test_get_page_finds_neighbours_by_volume_and_skips_gaps(fake):
    fake.docs["pg2"] = {"teksti": "full text", "ay_id": 77, "file_id": "0002", "pääsarja": "S", "alkuvuosi": 1600, "loppuvuosi": 1600}
    fake.search_response = {"hits": {"total": {"value": 3, "relation": "eq"}, "hits": [
        {"_id": "pg1", "_source": {"file_id": "0001"}}, {"_id": "pg2", "_source": {"file_id": "0002"}}, {"_id": "pg5", "_source": {"file_id": 5}}]}}
    text = await call("tuomiokirjat_get_page", page_id="pg2")
    assert "Previous page id: pg1" in text and "Next page id: pg5" in text and "full text" in text
    assert fake.calls[1][1]["query"] == {"term": {"ay_id": 77}}
    assert "No page with id 'nope'" in await call("tuomiokirjat_get_page", page_id="nope")


@pytest.mark.asyncio
async def test_voudintilit_collection_is_a_free_substring_filter_not_a_fixed_list(fake):
    for typed in ("Satakunnan", "satakunnan", "Uudenmaan"):  # a collection the code has never heard of works the same
        await call("voudintilit_search", keyword="smör", collection=typed)
        filters = fake.calls[-1][1]["query"]["bool"]["filter"]
        assert filters == [{"wildcard": {"aineistokokonaisuus.keyword": {"value": f"*{typed}*", "case_insensitive": True}}}]
    from server import mcp

    async with Client(mcp) as c:
        tool = next(t for t in await c.list_tools() if t.name == "voudintilit_search")
    assert "enum" not in str(tool.inputSchema["properties"]["collection"])  # no list of allowed values in the schema


@pytest.mark.asyncio
async def test_ready_endpoint_counts_every_corpus_and_reports_the_prompt_version(fake):
    from starlette.testclient import TestClient
    from server import mcp

    app = mcp.http_app(path="/mcp/")  # custom routes live on the HTTP app
    with TestClient(app) as http:
        assert http.get("/health").json() == {"status": "ok"}
        body = http.get("/ready").json()
    assert body["status"] == "ready" and body["documents"] == {"df": 42, "voudintilit": 42, "tuomiokirjat": 42, "perukirjat": 42, "ortodoksiset_kirkonkirjat": 42}
    assert len(body["prompts"]["version"]) == 12 and body["prompts"]["approx_tokens"] > 0


@pytest.mark.asyncio
async def test_main_loads_every_corpus():
    """main.py is what production runs: importing it must register every corpus's tools."""
    import corpora
    import main  # noqa: F401
    from server import mcp

    async with Client(mcp) as c:
        names = {t.name for t in await c.list_tools()}
    assert {f"{corpus}_search" for corpus in corpora.CORPORA} <= names


# --- Astia links ----------------------------------------------------------------------------------

DOUBLED = "https://astia.narc.fi/uusiastia//viewer/?fileId=6726167108&aineistoId=657358791"
CORRECT = "https://astia.narc.fi/uusiastia/viewer/?fileId=6726167108&aineistoId=657358791"


@pytest.mark.asyncio
async def test_a_page_without_a_link_gets_no_astia_line(fake):
    hit = {"_id": "v1", "_source": {"teksti": "x", "ay_id": 5, "file_id": "0003", "arkistoyksikkö": "Tilikirja", "alkuvuosi": 1590, "loppuvuosi": 1590}}
    fake.search_response = {"hits": {"total": {"value": 1, "relation": "eq"}, "hits": [hit]}}
    assert "Astia" not in await call("voudintilit_search", keyword="x")


def test_the_mcp_path_comes_from_the_environment_and_is_normalised(monkeypatch):
    import main

    for given, expected in [(None, "/mcp/"), ("", "/mcp/"), ("/", "/mcp/"), ("/mcp-test/", "/mcp-test/"), ("/mcp-test", "/mcp-test/"), ("mcp-test", "/mcp-test/")]:
        if given is None:
            monkeypatch.delenv("MCP_PATH", raising=False)
        else:
            monkeypatch.setenv("MCP_PATH", given)
        assert main.mcp_path() == expected, f"MCP_PATH={given!r}"


def test_both_the_slash_and_the_no_slash_address_are_answered_without_a_redirect():
    """Claude's connector form strips the trailing slash. Without this, /mcp is answered with a redirect to /mcp/, which behind a load
    balancer points to http:// and makes Claude fail to connect."""
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route
    from starlette.testclient import TestClient

    import main

    async def endpoint(request):
        return PlainTextResponse(request.url.path)

    def app_with(path, middleware):
        app = Starlette(routes=[Route(path, endpoint, methods=["POST"])])
        if middleware:
            app.add_middleware(main.AcceptBothSlashes, path=path)
        return TestClient(app)

    plain = app_with("/mcp/", middleware=False).post("/mcp", follow_redirects=False)
    assert plain.status_code == 307 and plain.headers["location"].endswith("/mcp/")  # the problem, reproduced
    for path in ("/mcp/", "/mcp-test/"):
        client = app_with(path, middleware=True)
        for address in (path, path.rstrip("/")):
            response = client.post(address, follow_redirects=False)
            assert response.status_code == 200 and response.text == path, (path, address, response.status_code)
        assert client.post(path.rstrip("/") + "x", follow_redirects=False).status_code == 404  # only that one path is rewritten


def test_the_real_mcp_app_completes_a_handshake_at_the_address_without_a_slash():
    from starlette.testclient import TestClient

    import main
    from server import mcp

    corpora = __import__("corpora")
    corpora.load_all()
    app = mcp.http_app(path="/mcp/")
    app.add_middleware(main.AcceptBothSlashes, path="/mcp/")
    body = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "probe", "version": "1"}}}
    headers = {"Accept": "application/json, text/event-stream"}
    with TestClient(app) as client:
        for address in ("/mcp", "/mcp/"):
            response = client.post(address, json=body, headers=headers, follow_redirects=False)
            assert response.status_code == 200 and response.headers.get("mcp-session-id"), (address, response.status_code)


@pytest.mark.asyncio
async def test_the_call_log_line_has_the_tool_and_the_outcome_but_never_the_arguments(caplog):
    import logging

    from utils.tooling import UserError, safe_tool

    @safe_tool
    async def some_search(keyword: str, research_context: str | None = None):
        if keyword.startswith("bad"):
            raise UserError(f"the keyword {keyword!r} is not allowed")
        return "found it"

    with caplog.at_level(logging.INFO):
        assert await some_search(keyword="Matti 010170-123A", research_context="family history of Meikäläinen") == "found it"
        assert "not allowed" in await some_search(keyword="bad Meikäläinen")  # the caller is still told why
    assert "some_search -> ok in" in caplog.text and "some_search -> rejected in" in caplog.text
    for secret in ("Matti", "010170", "Meikäläinen", "family history", "keyword"):
        assert secret not in caplog.text, secret


@pytest.mark.asyncio
async def test_ready_logs_why_it_failed_but_tells_the_caller_only_the_class(fake, caplog, monkeypatch):
    import logging

    from starlette.testclient import TestClient
    from server import mcp

    async def boom(index):
        raise RuntimeError("secret detail at /var/lib/es")

    monkeypatch.setattr(fake, "count", boom)
    app = mcp.http_app(path="/mcp/")
    with caplog.at_level(logging.ERROR, logger="ka_mcp"), TestClient(app) as http:
        response = http.get("/ready")
    assert response.status_code == 503 and response.json() == {"status": "not ready", "reason": "RuntimeError"}
    assert "secret detail" not in response.text  # not shown to whoever calls the endpoint ...
    assert "secret detail at /var/lib/es" in caplog.text and "Traceback" in caplog.text  # ... but in the log, where the operator looks


def test_the_client_reads_its_settings_from_the_environment_when_first_used(monkeypatch):
    created = {}

    class Recorder:
        def __init__(self, url, **kwargs):
            created.update(url=url, **kwargs)

    monkeypatch.setattr(es, "_client", None)
    monkeypatch.setattr(es, "AsyncElasticsearch", Recorder)
    monkeypatch.setenv("ES_URL", "http://es.example:9200")
    monkeypatch.setenv("ES_API_KEY", "key-123")
    first = es.client()
    assert created == {"url": "http://es.example:9200", "api_key": "key-123", "request_timeout": 30}
    assert es.client() is first  # one client for the whole process


def test_a_missing_es_url_says_which_variable_to_define(monkeypatch):
    monkeypatch.setattr(es, "_client", None)
    monkeypatch.delenv("ES_URL", raising=False)
    with pytest.raises(RuntimeError, match="ES_URL is not set"):
        es.client()