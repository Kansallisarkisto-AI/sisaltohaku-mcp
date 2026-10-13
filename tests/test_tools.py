"""Smoke tests: the query builders on their own, then the tools through a real in-memory MCP client
against a fake Elasticsearch client that records the request bodies it receives."""
import re
import json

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
    from corpora import CORPORA, general_tool_names
    from server import mcp

    async with Client(mcp) as c:
        names = {t.name for t in await c.list_tools()}
    for corpus in CORPORA:
        assert f"{corpus}_search" in names, f"{corpus} registers no {corpus}_search tool"
        assert any(n.startswith(f"{corpus}_get_") for n in names), f"{corpus} registers no {corpus}_get_* tool"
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
    assert re.search(r"1[-–]1 of 10,000\+", text) and "total is a floor" in text  # either dash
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
    assert body["status"] == "ready" and body["documents"] == {"df": 42, "voudintilit": 42, "tuomiokirjat": 42}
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


def test_astia_link_collapses_repeated_slashes_in_the_path_only():
    from utils.tooling import astia_link, astia_lines

    assert astia_link(DOUBLED) == CORRECT
    assert astia_link(CORRECT) == CORRECT  # already right: untouched
    assert astia_link("  https://astia.narc.fi/uusiastia///viewer/?a=b//c ") == "https://astia.narc.fi/uusiastia/viewer/?a=b//c"  # scheme and query keep their //
    assert astia_lines({"url": DOUBLED}) == [f"Astia: {CORRECT}"]
    assert astia_lines({}) == [] and astia_lines({"url": ""}) == []


@pytest.mark.asyncio
async def test_search_and_get_page_show_links_in_their_correct_form(fake):
    hit = {"_id": "pg2", "_source": {"teksti": "x", "ay_id": 77, "file_id": 2, "pääsarja": "S", "alkuvuosi": 1700, "loppuvuosi": 1700, "url": DOUBLED}}
    fake.search_response = {"hits": {"total": {"value": 1, "relation": "eq"}, "hits": [hit]}}
    text = await call("tuomiokirjat_search", keyword="x")
    assert f"Astia: {CORRECT}" in text and "uusiastia//" not in text

    fake.docs["pg2"] = dict(hit["_source"])
    text = await call("tuomiokirjat_get_page", page_id="pg2")
    assert f"Astia: {CORRECT}" in text and "uusiastia//" not in text


@pytest.mark.asyncio
async def test_a_page_without_a_link_gets_no_astia_line(fake):
    hit = {"_id": "v1", "_source": {"teksti": "x", "ay_id": 5, "file_id": "0003", "arkistoyksikkö": "Tilikirja", "alkuvuosi": 1590, "loppuvuosi": 1590}}
    fake.search_response = {"hits": {"total": {"value": 1, "relation": "eq"}, "hits": [hit]}}
    assert "Astia" not in await call("voudintilit_search", keyword="x")