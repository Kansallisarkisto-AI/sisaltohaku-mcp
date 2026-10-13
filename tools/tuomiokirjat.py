"""Tuomiokirjat (Finnish lower-court records, 1610–1931): tuomiokirjat_search and tuomiokirjat_get_page.
What the model reads about it is in prompts.py."""

from typing import Annotated

from pydantic import Field

from server import mcp
from utils.es import contains, get_page, keyword_clause, search, year_overlap
from utils.params import Fuzzy, Keyword, Limit, MatchAll, Offset, ResearchContext, YearMax, YearMin, PageId
from prompts import TOOLS
from utils.tooling import DEFAULT_LIMIT, astia_lines, check_search_args, render_search, safe_tool, snippet, to_int, years, page_not_found

INDEX = "tuomiokirjat"
UNIT = "pages"  # what one document is
YEAR_FIELDS = ("alkuvuosi", "loppuvuosi")  # (start, end): describe_collections reports the dated range from these
REQUIRES = {"keyword": ["aineistokokonaisuus", "pääsarja"], "numeric": ["alkuvuosi", "loppuvuosi", "ay_id"], "text": ["teksti"]}


def _page_label(hit: dict) -> str:
    # pääsarja is the series (a town court for the 17th–18th centuries, the record type later);
    # arkistoyksikkö the unit. Both can repeat the same words, so say each only once.
    parts = [p for p in dict.fromkeys([hit.get("pääsarja", ""), hit.get("arkistoyksikkö", "")]) if p]
    return f"{' / '.join(parts) or '(untitled volume)'}, {years(hit.get('alkuvuosi'), hit.get('loppuvuosi'))}, p. {to_int(hit.get('file_id')) or '?'}"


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


@mcp.tool(name="tuomiokirjat_search", annotations={"title": "Tuomiokirjat - haku", "readOnlyHint": True}, description=TOOLS["tuomiokirjat_search"])
@safe_tool
async def tuomiokirjat_search(
    keyword: Keyword,
    offset: Offset = 0,
    limit: Limit = DEFAULT_LIMIT,
    collection: Annotated[
        str | None,
        Field(description="The archive: a case-insensitive substring of a court's or district's name, e.g. 'Turun raastuvanoikeuden', 'Etelä-Pohjanmaan', 'Vaasan hovioikeuden'."),
    ] = None,
    series: Annotated[
        str | None,
        Field(description="The series: a case-insensitive substring. A town court's name for the 17th-18th centuries; the record type later — 'Varsinaisten asioiden pöytäkirjat' (cases), 'Ilmoitusasioiden pöytäkirjat' (registrations)."),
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
        *([contains("pääsarja.keyword", series)] if series else []),
        *year_overlap("alkuvuosi", "loppuvuosi", year_min, year_max),
    ]
    result = await search(INDEX, text_field="teksti", limit=limit, offset=offset, must=[clause], filters=filters)
    return render_search("Tuomiokirjat", keyword, result, offset, limit, _render_hit, notes)


@mcp.tool(name="tuomiokirjat_get_page", annotations={"title": "Tuomiokirjat - sivu", "readOnlyHint": True}, description=TOOLS["tuomiokirjat_get_page"])
@safe_tool
async def tuomiokirjat_get_page(page_id: PageId) -> str:
    page = await get_page(INDEX, page_id)
    if page is None:
        return page_not_found(page_id, "tuomiokirjat_search")
    lines = [
        f"--- {_page_label(page)} ---",
        f"Archive: {page.get('aineistokokonaisuus', '')}",
        f"Page id: {page['id']}",
        f"Previous page id: {page['previous_page_id'] or '(none)'}",
        f"Next page id: {page['next_page_id'] or '(none)'}",
    ]
    lines += astia_lines(page)
    return "\n".join([*lines, "", page.get("teksti", "").strip() or "(empty page)"])
