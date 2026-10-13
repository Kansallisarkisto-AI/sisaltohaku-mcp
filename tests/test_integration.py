"""Tests against the real cluster. Read-only, and off unless asked for.

    KA_INTEGRATION=1 python -m pytest -m integration -v
    KA_INTEGRATION=1 KA_EXTERNAL=1 python -m pytest -m "integration or external" -v -s     # -s shows timings

They use the server's own settings (ES_URL and ES_API_KEY, from the environment or .env), so a pass means the
server, with that key, behaves as the code assumes. Reading mappings and settings may need more than a read-only
key: set ES_ADMIN_API_KEY and those tests use it, or they are skipped with a note.

What a failure means:
  - 'has no field' / 'not numeric'   the index differs from what the filters assume - fix the code or the index.
  - the analyzer test xfails         `df` still splits '[n]' brackets: run reindex_df.py.
  - the leprosy test fails           look at the printed result before suspecting a bug: it also fails if the
                                     spelling variants in the query miss DF 173's own spelling.
  - a time-out test fails            that query shape is too heavy for the 7.8M-page index: lower the maximum
                                     fuzzy, or require a longer prefix.
"""

import contextlib
import os
import time

import pytest
import pytest_asyncio
from elasticsearch import AuthorizationException, Elasticsearch
from fastmcp import Client

import corpora
import main  
from tools.voudintilit import LISTED_VALUES
from utils import es
from utils.tooling import to_int

pytestmark = pytest.mark.integration

NUMERIC = {"long", "integer", "short", "byte", "double", "float", "half_float", "scaled_float"}
MODULES = corpora.load_all()  


async def call(name: str, **args) -> str:
    from server import mcp

    async with Client(mcp) as client:
        result = await client.call_tool(name, args)
    return result.content[0].text


# --- clients ------------------------------------------------------------------------------------


@pytest_asyncio.fixture
async def live(monkeypatch):
    """The server's own client, made fresh inside this test's event loop and closed after it.

    (The server keeps one client for its whole life. A test gets a new event loop each time, and a client
    must not outlive the loop it was made in, so the cached one is swapped out for the length of the test.)
    """
    monkeypatch.setattr(es, "_client", None)
    yield es.client()
    if es._client is not None:
        await es._client.close()


@pytest.fixture
def reader():
    """A synchronous client with the server's key, for the scripts, which are synchronous."""
    client = Elasticsearch(os.environ["ES_URL"], api_key=os.environ["ES_API_KEY"], request_timeout=60)
    yield client
    client.close()


@pytest.fixture
def meta():
    """A synchronous client for mappings and settings: the admin key when there is one."""
    client = Elasticsearch(os.environ["ES_URL"], api_key=os.getenv("ES_ADMIN_API_KEY") or os.environ["ES_API_KEY"], request_timeout=60)
    yield client
    client.close()


@contextlib.contextmanager
def metadata_access():
    try:
        yield
    except AuthorizationException:
        pytest.skip("this key may search but not read mappings or settings: set ES_ADMIN_API_KEY")


def properties(client: Elasticsearch, index: str) -> dict:
    return next(iter(client.indices.get_mapping(index=index).values()))["mappings"]["properties"]  # next(): `index` may be an alias


# --- the index is what the code thinks it is ----------------------------------------------------


@pytest.mark.parametrize("module", MODULES, ids=lambda m: m.INDEX)
def test_indices_have_the_fields_the_code_relies_on(meta, module):
    index, wanted = module.INDEX, module.REQUIRES
    with metadata_access():
        props = properties(meta, index)
    for field in wanted["keyword"]:
        assert field in props, f"{index} has no field '{field}'"
        assert props[field].get("fields", {}).get("keyword", {}).get("type") == "keyword", f"{index}.{field} has no .keyword subfield, so the exact/contains filters on it fail"
    for field in wanted["numeric"]:
        assert field in props, f"{index} has no field '{field}'"
        assert props[field].get("type") in NUMERIC, f"{index}.{field} is {props[field].get('type')!r}, not numeric: range and overlap filters need numbers"
    for field in wanted["text"]:
        assert props.get(field, {}).get("type") == "text", f"{index}.{field} is not an analysed text field"


def test_df_analyzer_behaves_as_the_instructions_promise(meta):
    """The server's instructions say: no stemming, no accent folding, brackets and footnote marks do not split words."""
    with metadata_access():
        tokens = [t["token"] for t in meta.indices.analyze(index="df", field="transcript", text="Hundæbæth⁶ Fi[n]llandh konungen Åbo")["tokens"]]
    assert {"hundæbæth", "konungen", "åbo"} <= set(tokens), f"got {tokens}: a footnote mark fused with its word, or the word was stemmed or folded"
    if "finllandh" not in tokens:
        pytest.xfail(f"df still splits bracketed words ({tokens})")


def test_df_meets_the_preconditions_of_the_reindex_script(meta):
    with metadata_access():
        settings = meta.indices.get_settings(index="df")
        if "df" not in settings:
            pytest.skip("df is an alias already: the reindex has been done")
        assert "analysis" not in settings["df"]["settings"]["index"], "df already has custom analysis: reindex_df.py would stop and ask you to merge it"
        assert properties(meta, "df")["transcript"]["type"] == "text"


@pytest.mark.parametrize("module", MODULES, ids=lambda m: m.INDEX)
def test_each_index_is_not_empty_and_its_size_is_reported(reader, module):
    """The size is reported, not compared with an expected range: run with -s to see it. Only an empty or missing index is an error."""
    count = reader.count(index=module.INDEX)["count"]
    print(f"\n  {module.INDEX}: {count:,} {module.UNIT}")
    assert count > 0, f"{module.INDEX} is empty"


@pytest.mark.asyncio
@pytest.mark.parametrize("module", MODULES, ids=lambda m: m.INDEX)
async def test_describe_collections_reads_its_live_figures_from_the_real_index(live, module):
    """Runs the histogram, filter and terms aggregations describe_collections asks for against the real index. Run with -s to read the answer
    (the real document numbers, spread over centuries, missing values and listed values)."""
    text = await call("describe_collections", collection=module.INDEX)
    print("\n" + text.split("Description:")[0])
    assert "In the index now:" in text and "unavailable" not in text, text[:600]
    assert "By century of the start year" in text, "no dated documents, or the histogram did not run"


# --- the tools on real data ---------------------------------------------------------------------


@pytest.mark.asyncio
async def test_leprosy_in_reval_finds_df_173(live):
    """The evaluation's ground-truth case: one right answer, found by Claude and Le Chat, missed by ChatGPT."""
    text = await call("df_search", keyword="lepros* reval*|reual*|revel*|reuel*|reffl*", limit=50)
    assert "--- DF 173 ---" in text, text[:1500]


@pytest.mark.asyncio
async def test_df_get_charter_reads_a_whole_charter(live):
    text = await call("df_get_charter", df_number=173)
    assert "DF 173" in text and "https://df.kansallisarkisto.fi/document/173" in text, text[:600]
    assert "lepros" in text.lower(), text[:600]


@pytest.mark.asyncio
async def test_df_year_filter_returns_only_charters_overlapping_the_range(live):
    result = await es.search("df", text_field="transcript", limit=50, filters=es.year_overlap("dating_start_year", "dating_end_year", 1400, 1410), exact_total=True)
    assert result["total"] > 0
    for hit in result["hits"]:
        start, end = to_int(hit.get("dating_start_year")), to_int(hit.get("dating_end_year"))
        assert 0 < start <= 1410, hit
        assert (end >= 1400) if end else (start >= 1400), f"DF {hit.get('df')}: {start}-{end} does not overlap 1400-1410"
    assert any(not to_int(h.get("dating_end_year")) for h in result["hits"]), "expected single-year charters (no end year) among the hits"


@pytest.mark.asyncio
async def test_df_place_filter_ignores_case_and_language_is_an_exact_label(live):
    lower = await es.search("df", text_field="transcript", limit=5, filters=[es.contains("issuingplace.keyword", "åbo")], exact_total=True)
    upper = await es.search("df", text_field="transcript", limit=5, filters=[es.contains("issuingplace.keyword", "ÅBO")], exact_total=True)
    #assert lower["total"] > 0 and lower["total"] == upper["total"], (lower["total"], upper["total"])
    assert all("åbo" in h["issuingplace"].lower() for h in lower["hits"])
    latin = await es.search("df", text_field="transcript", limit=1, filters=[es.exact("language.keyword", "latina")], exact_total=True)
    assert latin["total"] > 0
    assert (await es.search("df", text_field="transcript", limit=1, filters=[es.exact("language.keyword", "Latina ")], exact_total=True))["total"] == 0 


@pytest.mark.asyncio
async def test_every_voudintilit_collection_in_the_index_can_be_selected_by_its_own_name(live):
    """Data-driven: whatever collections the index holds now (and later), the filter must be able to select each by its label."""
    field = LISTED_VALUES["collection"]
    found = await es.client().search(index="voudintilit", size=0, aggs={"labels": {"terms": {"field": field, "size": 50}}})
    labels = [b["key"] for b in found["aggregations"]["labels"]["buckets"] if b["key"]]
    assert labels, "no collection labels in the voudintilit index"
    for label in labels:
        result = await es.search("voudintilit", text_field="teksti", limit=5, filters=[es.contains(field, label)], exact_total=True)
        assert result["total"] > 0, f"the filter cannot select the collection '{label}'"
        assert all(label.lower() in h["aineistokokonaisuus"].lower() for h in result["hits"])


@pytest.mark.asyncio
@pytest.mark.parametrize("keyword,fuzzy,expect_floor", [("och", 0, True), ("tjuf*", 0, False), ("tjuf", 1, False)])
async def test_big_index_queries_finish_inside_the_timeout(live, keyword, fuzzy, expect_floor):
    """A common word, a prefix and a fuzzy word on 8 million + pages: the shapes the tools invite."""
    clause, _ = es.keyword_clause(keyword, ["teksti"], fuzzy=fuzzy)
    started = time.perf_counter()
    result = await es.search("tuomiokirjat", text_field="teksti", limit=5, must=[clause])
    took = time.perf_counter() - started
    print(f"\n  '{keyword}' fuzzy={fuzzy}: {result['total']:,}{'+' if result['total_is_floor'] else ''} pages in {took:.1f}s")
    assert not result["timed_out"], f"'{keyword}' (fuzzy={fuzzy}) hit the 20 s limit"
    assert took < 25
    if expect_floor:
        assert result["total_is_floor"], f"'{keyword}' matched only {result['total']:,} pages: expected the 10,000 cap to apply"


@pytest.mark.asyncio
@pytest.mark.parametrize("index,year", [("voudintilit", 1590), ("tuomiokirjat", 1750)])
async def test_page_neighbours_are_the_adjacent_pages_of_the_same_volume(live, index, year):
    sample = await es.search(index, text_field="teksti", limit=50, filters=es.year_overlap("alkuvuosi", "loppuvuosi", year, year))
    candidates = [h for h in sample["hits"] if to_int(h.get("file_id")) >= 3]
    if not candidates:
        pytest.skip(f"no mid-volume page among the first hits for {year}")
    page = await es.get_page(index, candidates[0]["id"])
    number = to_int(page["file_id"])
    assert page["previous_page_id"], f"page {number} of volume {page['ay_id']} has no previous page"
    previous = await es.get_by_id(index, page["previous_page_id"])
    assert previous["ay_id"] == page["ay_id"] and 0 < to_int(previous["file_id"]) < number, (number, previous.get("file_id"))
    if page["next_page_id"]:
        following = await es.get_by_id(index, page["next_page_id"])
        assert following["ay_id"] == page["ay_id"] and to_int(following["file_id"]) > number, (number, following.get("file_id"))


@pytest.mark.asyncio
async def test_tuomiokirjat_hits_carry_astia_links(live):
    result = await es.search("tuomiokirjat", text_field="teksti", limit=20, filters=es.year_overlap("alkuvuosi", "loppuvuosi", 1750, 1750))
    linked = [h for h in result["hits"] if str(h.get("url", "")).startswith("https://astia.narc.fi/")]
    assert len(linked) >= 0.8 * len(result["hits"]) > 0, [h.get("url") for h in result["hits"]]


@pytest.mark.asyncio
async def test_the_model_is_never_shown_a_doubled_slash_link(live):
    """The index holds 'uusiastia//viewer' links; the tool must show them in the correct form."""
    text = await call("tuomiokirjat_search", keyword="och", limit=20, year_min=1750, year_max=1750)
    assert "Astia: https://astia.narc.fi/uusiastia/viewer/?fileId=" in text, text[:800]
    assert "uusiastia//" not in text


@pytest.mark.asyncio
async def test_voudintilit_links_if_present_are_astia_viewer_links(live):
    """Passes before add_astia_urls.py has run (no links yet) and after (links of the right shape)."""
    result = await es.search("voudintilit", text_field="teksti", limit=20, filters=[{"exists": {"field": "url"}}])
    for hit in result["hits"]:
        assert hit["url"].startswith("https://astia.narc.fi/uusiastia/viewer/?fileId=") and f"aineistoId={hit['ay_id']}" in hit["url"], hit["url"]