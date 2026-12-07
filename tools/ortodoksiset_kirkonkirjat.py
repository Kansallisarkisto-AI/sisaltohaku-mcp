"""Ortodoksiset kirkonkirjat (Orthodox church records): ortodoksiset_kirkonkirjat_search and ortodoksiset_kirkonkirjat_get_page.
What the model reads about it is in prompts.py."""

from typing import Annotated

from pydantic import Field

from server import mcp
from utils.es import contains, get_page, keyword_clause, search, year_overlap
from utils.params import Fuzzy, Keyword, Limit, MatchAll, Offset, PageId, ResearchContext, YearMax, YearMin
from prompts import TOOLS
from usage_log import annotate
from utils.tooling import DEFAULT_LIMIT, astia_lines, check_search_args, page_not_found, render_search, safe_tool, snippet, to_int, years

INDEX = "ortodoksiset_kirkonkirjat"
UNIT = "pages"  # what one document is
LISTED_VALUES = {"collection": "aineistokokonaisuus.keyword"}  # shown by describe_collections so the model knows what to filter on
YEAR_FIELDS = ("alkuvuosi", "loppuvuosi")  # (start, end): describe_collections reports the dated range from these
REQUIRES = {"keyword": ["aineistokokonaisuus", "arkistoyksikkö"], "numeric": ["alkuvuosi", "loppuvuosi", "ay_id"], "text": ["teksti"]}


def _page_label(hit: dict) -> str:
    # pääsarja is always VÄESTÖREKISTERIARKISTO, so the label leads with arkistoyksikkö, which names the kind of record
    # ('Rippikirjat', 'Metrikka', ...); the parish archive is shown beneath, as Archive.
    unit = hit.get("arkistoyksikkö", "").strip()
    return f"{unit or '(untitled volume)'}, {years(hit.get('alkuvuosi'), hit.get('loppuvuosi'))}, p. {to_int(hit.get('file_id')) or '?'}"


def _subseries(hit: dict) -> str:
    return " / ".join(p for p in (hit.get("alasarja1"), hit.get("alasarja2"), hit.get("alasarja3")) if p)


def _render_hit(hit: dict) -> list[str]:
    lines = [f"--- {_page_label(hit)} ---", f"Archive: {hit.get('aineistokokonaisuus', '')}"]
    if _subseries(hit):
        lines.append(f"Subseries: {_subseries(hit)}")
    lines.append(f"Page id: {hit['id']}")
    lines += astia_lines(hit)
    lines.append(f"Text: {snippet(hit, 'teksti') or '(empty page)'}")
    return lines


@mcp.tool(name="ortodoksiset_kirkonkirjat_search", annotations={"title": "Ortodoksiset kirkonkirjat – haku", "readOnlyHint": True}, description=TOOLS["ortodoksiset_kirkonkirjat_search"])
@safe_tool
async def ortodoksiset_kirkonkirjat_search(
    keyword: Keyword,
    offset: Offset = 0,
    limit: Limit = DEFAULT_LIMIT,
    collection: Annotated[
        str | None,
        Field(description="The archive (the parish or church-record archive): a case-insensitive substring of its name. Call describe_collections for the values in use."),
    ] = None,
    record_type: Annotated[
        str | None,
        Field(description="The kind of record: a case-insensitive substring of the unit's name, e.g. 'Rippikirja' (communion books), 'Metrikka' (birth, marriage and death registers), 'Vihkimä' (marriages), 'Kuolin' (deaths), 'Kastettujen' (baptisms), 'Muuttokirjat' (migration), 'Pääkirja'. Call describe_collections for the full list."),
    ] = None,
    year_min: YearMin = None,
    year_max: YearMax = None,
    match_all: MatchAll = True,
    fuzzy: Fuzzy = 0,
    research_context: ResearchContext = None,
) -> str:
    check_search_args(keyword, limit, offset, year_min, year_max)
    clause, notes = keyword_clause(keyword, ["teksti"], match_all=match_all, fuzzy=fuzzy)
    filters = [
        *([contains("aineistokokonaisuus.keyword", collection)] if collection else []),
        *([contains("arkistoyksikkö.keyword", record_type)] if record_type else []),
        *year_overlap("alkuvuosi", "loppuvuosi", year_min, year_max),
    ]
    result = await search(INDEX, text_field="teksti", limit=limit, offset=offset, must=[clause], filters=filters)
    return render_search("Ortodoksiset kirkonkirjat", keyword, result, offset, limit, _render_hit, notes)


@mcp.tool(name="ortodoksiset_kirkonkirjat_get_page", annotations={"title": "Ortodoksiset kirkonkirjat – sivu", "readOnlyHint": True}, description=TOOLS["ortodoksiset_kirkonkirjat_get_page"])
@safe_tool
async def ortodoksiset_kirkonkirjat_get_page(page_id: PageId) -> str:
    page = await get_page(INDEX, page_id)
    annotate(found=page is not None)
    if page is None:
        return page_not_found(page_id, "ortodoksiset_kirkonkirjat_search")
    lines = [
        f"--- {_page_label(page)} ---",
        f"Archive: {page.get('aineistokokonaisuus', '')}",
        f"Page id: {page['id']}",
        f"Previous page id: {page['previous_page_id'] or '(none)'}",
        f"Next page id: {page['next_page_id'] or '(none)'}",
    ]
    lines += astia_lines(page)
    return "\n".join([*lines, "", page.get("teksti", "").strip() or "(empty page)"])