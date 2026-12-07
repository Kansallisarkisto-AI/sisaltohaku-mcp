"""prompts.py: that it agrees with the code and with the index, and that the tools describe the collections as prompts.py says."""

import asyncio
import copy
import re
from pathlib import Path

import pytest
from fastmcp import Client, FastMCP

import corpora
import prompts
import show_prompts
from utils import es
from utils.fingerprint import prompt_fingerprint


@pytest.fixture(scope="module")
def registered():
    """{tool name: tool} and the server instructions, exactly as a client receives them."""
    import main  # noqa: F401 - registers everything the way production does
    from server import mcp

    async def fetch():
        async with Client(mcp) as client:
            return await client.list_tools()

    return {t.name: t for t in asyncio.run(fetch())}, mcp.instructions


def collection_texts() -> list[str]:
    return [str(v) for info in prompts.COLLECTIONS.values() for k, v in info.items() if k != "tools"]


def shared_sentences() -> dict[str, str]:
    """The public text constants of prompts.py (INTRO, SEARCH_SYNTAX, ...). Not SERVER_INSTRUCTIONS, and not the private list built in code."""
    return {n: v for n, v in vars(prompts).items() if n.isupper() and not n.startswith("_") and isinstance(v, str) and n != "SERVER_INSTRUCTIONS"}


def everything_shown(registered) -> list[str]:
    tools, instructions = registered
    return [instructions, *(t.description for t in tools.values()), *collection_texts()]


# --- prompts.py agrees with the code ------------------------------------------------------------


def test_every_tool_has_a_description_and_every_description_a_tool(registered):
    tools, _ = registered
    assert set(prompts.TOOLS) == set(tools), f"descriptions without a tool: {sorted(set(prompts.TOOLS) - set(tools))}; tools without one: {sorted(set(tools) - set(prompts.TOOLS))}"


def test_collections_match_the_corpora_and_their_registered_tools(registered):
    tools, _ = registered
    assert set(prompts.COLLECTIONS) == set(corpora.CORPORA), "COLLECTIONS and CORPORA name different collections"
    for key, info in prompts.COLLECTIONS.items():
        assert {"title", "tools", *prompts.ALWAYS_SHOWN} <= set(info), f"{key} needs a title, tools, {', '.join(prompts.ALWAYS_SHOWN)}"
        registered_for_key = {name for name in tools if name.startswith(f"{key}_")}
        assert set(info["tools"]) == registered_for_key, f"{key}: lists {sorted(info['tools'])}, the registered tools are {sorted(registered_for_key)}"


def test_each_corpus_module_declares_what_the_tests_and_ready_endpoint_need():
    for module in corpora.load_all():
        assert isinstance(module.INDEX, str) and module.INDEX
        assert {"keyword", "numeric", "text"} <= set(module.REQUIRES), module.__name__
        assert module.UNIT and len(module.YEAR_FIELDS) == 2, f"{module.__name__} must declare UNIT and YEAR_FIELDS for describe_collections"


def test_every_module_in_tools_is_listed_in_corpora():
    """A tools/<name>.py that is not in corpora.py is never imported, so its tools silently do not exist."""
    on_disk = {path.stem for path in (Path(__file__).resolve().parent.parent / "tools").glob("*.py") if path.stem != "__init__"}
    listed = set(corpora.CORPORA) | set(corpora.GENERAL)
    assert on_disk == listed, f"in tools/ but not in corpora.py: {sorted(on_disk - listed)}; listed but no module: {sorted(listed - on_disk)}"


# --- the texts themselves -----------------------------------------------------------------------


def test_no_placeholder_is_left_in_anything_the_model_sees(registered):
    """A forgotten f-prefix leaves a literal {NAME} in a prompt."""
    for text in everything_shown(registered):
        assert not re.search(r"\{\w+\}", text), f"a {{placeholder}} is left in: {text[:80]!r}"


def test_every_text_is_clean_and_not_empty(registered):
    for text in everything_shown(registered):
        assert text and text == text.strip() and "\n\n\n" not in text and "  " not in text, f"stray whitespace or empty text: {text[:80]!r}"


def test_prose_collapses_wrapping_and_indentation_but_keeps_paragraphs():
    assert prompts.prose("""
        one two
          three   four

        five
    """) == "one two three four\n\nfive"
    assert prompts.prose("  a single line  ") == "a single line"
    assert prompts.prose(f"""
        {prompts.INTRO}

        next
    """) == prompts.INTRO + "\n\nnext"


def test_no_text_carries_the_line_breaks_of_its_source(registered):
    """A text written between triple quotes but not wrapped in prose() keeps its line breaks and indentation: every line break in a
    prompt would then be an accident of how the file was wrapped. Real paragraph breaks are blank lines (two newlines)."""
    for text in [*prompts.TOOLS.values(), *collection_texts(), *shared_sentences().values()]:
        assert not re.search(r"(?<!\n)\n(?!\n)", text), f"a single line break (a text not wrapped in prose()?): {text[:80]!r}"


def test_every_shared_sentence_is_used_somewhere(registered):
    shown = "\n".join(everything_shown(registered))
    shared = shared_sentences()
    assert shared, "no shared sentences found"
    unused = [name for name, value in shared.items() if value not in shown]
    assert not unused, f"shared sentences in prompts.py that no text uses: {unused}"


def test_the_always_shown_collection_line_is_short_and_each_collection_stays_a_reasonable_size(registered):
    _, instructions = registered
    for key, info in prompts.COLLECTIONS.items():
        line = ", ".join(info[k] for k in prompts.ALWAYS_SHOWN)
        assert f"{info['title']} ({', '.join(info['tools'])}): {line}" in instructions, f"{key}: its line is not in the server instructions"
        assert len(line) <= 300 and "\n" not in line, f"{key}: description and time period are in every conversation, so keep them to a line"
        assert sum(len(str(v)) for k, v in info.items() if k != "tools") <= 6_000, f"{key}: too much text for one describe_collections answer"


def test_no_text_states_a_fact_about_the_data_that_the_index_can_answer(registered):
    """Counts, years of coverage and regions are read live by describe_collections. The experts' time_period is the one place a period is written."""
    for name in ("df_search", "voudintilit_search", "tuomiokirjat_search"):
        without_example = "\n".join(line for line in prompts.TOOLS[name].splitlines() if not line.startswith("Example:"))  # an example's arguments are not facts
        found = re.findall(r"\b\d[\d,.]*\s?(?:%|million|charters|pages)|\b1[2-9]\d\d\b|Häme|Satakunta", without_example)
        assert not found, f"{name} states data facts that go stale when the data is updated: {found}"


# --- links --------------------------------------------------------------------------------------


def _portal_links(registered) -> list[str]:
    return sorted({link for text in everything_shown(registered) for link in re.findall(r"https://portti\.kansallisarkisto\.fi\S*", text)})


def test_portal_links_are_clean_and_each_collection_points_to_its_guide(registered):
    """A link must end on a letter or digit, so no full stop or bracket gets copied into it; and each collection's further reading names its guide
    (the one place a guide is written: the tool descriptions do not repeat it)."""
    links = _portal_links(registered)
    assert any(link.startswith("https://portti.kansallisarkisto.fi/arkistojen-portti") for link in links), links  # the portal itself, at whatever path it has now
    for link in links:
        assert link[-1].isalnum(), f"{link!r} ends in punctuation the model may copy into the link"
    for corpus, info in prompts.COLLECTIONS.items():
        reading = info.get("further_reading")
        if reading is None:  # a guide is optional: do not invent a link for a collection that has none yet
            continue
        assert "Arkistojen Portti guide" in reading and "portti.kansallisarkisto.fi/fi/aineisto-oppaat/" in reading, f"{corpus}: further_reading does not point to its portal guide"


@pytest.mark.external
def test_portal_links_still_resolve(registered):
    """The portal moved platform in summer 2026. Fetch every link we hand out, so a moved page is found here and not by a user."""
    import urllib.request

    for link in _portal_links(registered):
        request = urllib.request.Request(link, headers={"User-Agent": "sisaltohaku-prompt-check (Kansallisarkisto)"})
        with urllib.request.urlopen(request, timeout=30) as response:
            assert response.status == 200, f"{link} answered {response.status}"


def test_the_instructions_tell_the_model_never_to_build_an_astia_link(registered):
    """The one Astia rule worth guarding: a model that is shown a link must copy it, not build one."""
    _, instructions = registered
    assert "Never build, edit or guess" in instructions


# --- the version stamp --------------------------------------------------------------------------


def _server(description: str, instructions: str = "i") -> FastMCP:
    mcp = FastMCP(name="t", instructions=instructions)

    @mcp.tool(description=description)
    def ping(x: int = 0) -> str:
        return "pong"

    return mcp


def test_fingerprint_is_stable_and_changes_with_any_text_the_model_sees():
    base = asyncio.run(prompt_fingerprint(_server("describes ping")))
    assert base == asyncio.run(prompt_fingerprint(_server("describes ping")))
    assert base["version"] != asyncio.run(prompt_fingerprint(_server("describes ping differently")))["version"]
    assert base["version"] != asyncio.run(prompt_fingerprint(_server("describes ping", instructions="other")))["version"]


# --- describe_collections -----------------------------------------------------------------------


class IndexStub:
    def __init__(self, count=6876, first=1229, last_start=1520, last_end=1530, dated=None, fail=False):
        self.count_value, self.values, self.fail = count, (first, last_start, last_end), fail
        self.dated = count if dated is None else dated  # documents with a start year
        self.centuries = [(1200, 100), (1300, 800), (1400, 5000)]
        self.missing = {}  # label -> documents with no value in that field
        self.listed = []  # (value, count)
        self.last_aggs = {}  # what the tool asked for, to check the queries themselves

    async def count(self, index):
        if self.fail:
            raise RuntimeError("elasticsearch down")
        return {"count": self.count_value}

    async def search(self, **kw):
        first, last_start, last_end = self.values
        self.last_aggs = kw.get("aggs", {})
        found = {"first": {"value": first}, "last_start": {"value": last_start}, "last_end": {"value": last_end}}
        for name in kw.get("aggs", {}):  # answer each aggregation the tool asks for
            if name == "by_century":
                found[name] = {"buckets": [{"key": float(k), "doc_count": n} for k, n in self.centuries]}
            elif name.startswith("listed_"):
                found[name] = {"values": {"buckets": [{"key": k, "doc_count": n} for k, n in self.listed], "sum_other_doc_count": 0}}
            elif name.startswith("missing_"):
                found[name] = {"n": {"doc_count": self.missing.get(name[len("missing_"):], 0)}}
        return {"hits": {"total": {"value": self.dated, "relation": "eq"}}, "aggregations": found}


async def describe(monkeypatch, stub, edits=None, **args):
    from server import mcp

    corpora.load_all()
    data = copy.deepcopy(prompts.COLLECTIONS)
    for key, fields in (edits or {}).items():
        data[key].update(fields)
    monkeypatch.setattr(es, "_client", stub)
    monkeypatch.setattr(prompts, "COLLECTIONS", data)
    async with Client(mcp) as c:
        return (await c.call_tool("describe_collections", args)).content[0].text.replace("–", "-")  # the code may print either dash


@pytest.mark.asyncio
async def test_overview_lists_every_collection_with_live_figures_tools_and_description(monkeypatch):
    text = await describe(monkeypatch, IndexStub())
    for corpus in corpora.CORPORA:
        info = prompts.COLLECTIONS[corpus]
        expected = f"Description: {info['description']}, {info['time_period']}".replace("–", "-")  # describe() prints hyphens for either dash
        assert f"collection '{corpus}'" in text and expected in text
    assert "Tools: df_search, df_get_charter" in text
    assert "In the index now: 6,876 charters, dated 1229-1530." in text  # the later of the last start year and the last end year
    assert "Call describe_collections(collection=...)" in text and "Languages:" not in text  # the detail is for one collection
    assert "By century" not in text and "No value recorded" not in text  # nor are the live details


@pytest.mark.asyncio
async def test_one_collection_shows_every_key_in_the_order_written_with_labels_from_the_keys(monkeypatch):
    text = await describe(monkeypatch, IndexStub(first=1610, last_start=1931, last_end=1931), collection="tuomiokirjat")
    assert "In the index now: 6,876 pages, dated 1610-1931." in text
    assert text.index("Description:") < text.index("Time period:") < text.index("Content type:") < text.index("Further reading:")
    assert "Tuomiokirjat" in text and "'tools'" not in text and "Title:" not in text and "df_search" not in text


@pytest.mark.asyncio
async def test_collections_in_the_index_are_listed_with_counts_so_no_value_is_written_in_code(monkeypatch):
    stub = IndexStub(count=99125, first=1539, last_start=1635, last_end=1635)
    stub.listed = [("Hämeen voutikuntien tilejä", 61000), ("Satakunnan voutikuntien tilejä", 38125), ("", 3)]  # an empty label is not listed
    text = await describe(monkeypatch, stub, collection="voudintilit")
    assert "Collection values in the index (pages): Hämeen voutikuntien tilejä (61,000); Satakunnan voutikuntien tilejä (38,125)." in text
    stub.listed = [("Uudenmaan voutikuntien tilejä", 5000)] + stub.listed[:2]  # a collection added later appears with no code change
    assert "Uudenmaan voutikuntien tilejä (5,000)" in await describe(monkeypatch, stub, collection="voudintilit")
    assert "values in the index" not in await describe(monkeypatch, IndexStub(), collection="tuomiokirjat")  # tuomiokirjat has not opted in


@pytest.mark.asyncio
async def test_one_collection_shows_how_it_is_spread_what_is_missing_and_its_values_from_the_index(monkeypatch):
    stub = IndexStub(count=6876, first=1229, last_start=1520, last_end=1530, dated=6854)
    stub.missing = {"transcript": 2464, "place of issue": 2314, "language": 833}
    stub.listed = [("latina", 3000), ("ruotsi", 2000), ("latina, ruotsi", 40)]
    text = await describe(monkeypatch, stub, collection="df")
    assert "22 have no start year, so a year filter leaves them out." in text
    assert "By century of the start year (charters): 1200s 100; 1300s 800; 1400s 5,000." in text
    assert "No value recorded (charters): transcript 2,464 (36%); place of issue 2,314 (34%); language 833 (12%)." in text
    assert "Language values in the index (charters): latina (3,000); ruotsi (2,000); latina, ruotsi (40)." in text
    plain = await describe(monkeypatch, IndexStub(), collection="df")  # nothing missing, nothing undated
    assert "no start year" not in plain and "No value recorded (charters): transcript 0 (0%)" in plain


@pytest.mark.asyncio
async def test_a_value_counts_as_missing_when_it_is_absent_or_an_empty_string(monkeypatch):
    """Found on the real index: the exists query treats "" as present, and 833 df charters have an empty language label."""
    stub = IndexStub()
    await describe(monkeypatch, stub, collection="df")
    for label, field in (("transcript", "transcript"), ("place of issue", "issuingplace"), ("language", "language")):
        should = stub.last_aggs[f"missing_{label}"]["aggs"]["n"]["filter"]["bool"]["should"]
        assert {"bool": {"must_not": [{"exists": {"field": field}}]}} in should, f"{label}: absent values are not counted"
        assert {"term": {f"{field}.keyword": ""}} in should, f"{label}: empty strings are not counted"


@pytest.mark.asyncio
async def test_a_new_key_in_prompts_appears_without_any_code_change(monkeypatch):
    text = await describe(monkeypatch, IndexStub(), edits={"df": {"known_gaps": "36% catalogued but not transcribed", "access_restrictions": "none"}}, collection="df")
    assert "Known gaps: 36% catalogued but not transcribed" in text and "Access restrictions: none" in text


@pytest.mark.asyncio
async def test_an_unreachable_index_does_not_stop_the_experts_text(monkeypatch):
    text = await describe(monkeypatch, IndexStub(fail=True), collection="df")
    assert "Live figures from the index are unavailable right now." in text and "Description: Medieval charters" in text


@pytest.mark.asyncio
async def test_the_collection_parameter_is_limited_to_the_real_collections():
    from server import mcp

    corpora.load_all()
    async with Client(mcp) as c:
        tool = next(t for t in await c.list_tools() if t.name == "describe_collections")
    options = [o for o in tool.inputSchema["properties"]["collection"]["anyOf"] if "enum" in o][0]["enum"]
    assert options == corpora.CORPORA


# --- show_prompts.py ----------------------------------------------------------------------------


def test_show_prompts_says_what_is_always_shown_and_what_is_on_request(registered):
    tools, instructions = registered
    text = show_prompts.render("full")
    assert "ALWAYS SHOWN" in text and "ON REQUEST ONLY" in text and instructions in text
    for name, tool in tools.items():
        assert f"TOOL {name}" in text and tool.description in text
    assert "Parameters:" in text and "keyword (string, required)" in text
    for info in prompts.COLLECTIONS.values():
        assert info["title"] in text


def test_show_prompts_reports_the_token_numbers_without_a_limit():
    import main  # noqa: F401
    from server import mcp

    stamp = asyncio.run(prompt_fingerprint(mcp))
    text = show_prompts.render("sizes")
    assert f"~{stamp['approx_tokens']:,} tokens ALWAYS shown" in text and stamp["version"] in text
    assert "budget" not in text.lower() and not hasattr(prompts, "TOKEN_BUDGET")


def test_show_prompts_notes_texts_longer_than_the_cut_some_clients_apply():
    assert show_prompts.cap_note("Server instructions", 3000) == "   <- Claude Code cuts everything after 2,048 characters (952 lost)"
    assert "cuts everything" in show_prompts.cap_note("df_search: description", 2100)
    assert show_prompts.cap_note("df_search: description", 2048) == "" and show_prompts.cap_note("df_search: parameters", 9999) == ""  # only descriptions and instructions are cut


def test_show_prompts_live_view_reports_the_real_document_numbers(monkeypatch):
    corpora.load_all()
    monkeypatch.setattr(es, "_client", IndexStub(count=8576637, first=1610, last_start=1931, last_end=1931))
    text = show_prompts.render("live")
    assert text.count("In the index now: 8,576,637") == len(prompts.COLLECTIONS) and "By century of the start year" in text


def test_show_prompts_collections_view_marks_the_always_shown_line_and_hides_structure():
    text = show_prompts.render("collections")
    assert text.count("[ALWAYS shown, in this collection's line in the server instructions]") == len(prompts.COLLECTIONS) * len(prompts.ALWAYS_SHOWN)
    assert "Further reading:" in text and "Title:" not in text and "'tools'" not in text


def test_show_prompts_command_line(capsys):
    assert show_prompts.main(["--sizes"]) == 0
    assert "SIZES" in capsys.readouterr().out