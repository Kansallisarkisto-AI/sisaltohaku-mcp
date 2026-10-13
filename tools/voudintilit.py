"""Voudintilit (bailiff accounts, Häme and Satakunta 1539–1635): voudintilit_search and voudintilit_get_page.
What the model reads about it is in prompts.py."""

from typing import Annotated

from pydantic import Field

from server import mcp
from utils.es import contains, get_page, keyword_clause, search, year_overlap
from utils.params import Fuzzy, Keyword, Limit, MatchAll, Offset, ResearchContext, YearMax, YearMin, PageId
from prompts import TOOLS
from utils.tooling import DEFAULT_LIMIT, astia_lines, check_search_args, render_search, safe_tool, snippet, to_int, years, page_not_found

INDEX = "voudintilit"
UNIT = "pages"  # what one document is
YEAR_FIELDS = ("alkuvuosi", "loppuvuosi")  # (start, end): describe_collections reports the dated range from these
REQUIRES = {"keyword": ["aineistokokonaisuus", "arkistoyksikkö"], "numeric": ["alkuvuosi", "loppuvuosi", "ay_id"], "text": ["teksti"]}

# Keyword fields whose values are worth listing: describe_collections shows the ones in the index right now, with counts, so no
# value is written into the code or the prompts. {label shown: field}. The labels are Finnish genitives ('Hämeen voutikuntien
# tilejä'), so the filter takes a substring written as in the label: 'Hämeen' matches, 'Häme' does too, 'Satakunta' does not.
LISTED_VALUES = {"collection": "aineistokokonaisuus.keyword"}


def _page_label(hit: dict) -> str:
    book = hit.get("arkistoyksikkö") or "(untitled account book)"
    return ", ".join(p for p in (book, years(hit.get("alkuvuosi"), hit.get("loppuvuosi")), f"p. {to_int(hit.get('file_id')) or '?'}") if p)


def _render_hit(hit: dict) -> list[str]:
    lines = [f"--- {_page_label(hit)} ---", f"Collection: {hit.get('aineistokokonaisuus', '')}", f"Page id: {hit['id']}"]
    lines += astia_lines(hit)
    lines.append(f"Text: {snippet(hit, 'teksti') or '(empty page)'}")
    return lines


@mcp.tool(name="voudintilit_search", annotations={"title": "Voudintilit - haku", "readOnlyHint": True}, description=TOOLS["voudintilit_search"])
@safe_tool
async def voudintilit_search(
    keyword: Keyword,
    offset: Offset = 0,
    limit: Limit = DEFAULT_LIMIT,
    collection: Annotated[str | None, Field(description="Substring of a collection's Finnish name, as written in the labels (genitive, e.g. 'Hämeen'); see describe_collections.")] = None,
    account_book: Annotated[str | None, Field(description="Case-insensitive substring of the account book's Finnish title ('Sääksmäen', 'Hämeen linnan', 'Maakirja').")] = None,
    year_min: YearMin = None,
    year_max: YearMax = None,
    match_all: MatchAll = True,
    fuzzy: Fuzzy = 0,
    research_context: ResearchContext = None,
) -> str:
    check_search_args(keyword, limit, offset, year_min, year_max)
    clause, notes = keyword_clause(keyword, ["teksti"], match_all=match_all, fuzzy=fuzzy)
    filters = [
        *([contains(LISTED_VALUES["collection"], collection)] if collection else []),
        *([contains("arkistoyksikkö.keyword", account_book)] if account_book else []),
        *year_overlap("alkuvuosi", "loppuvuosi", year_min, year_max),
    ]
    result = await search(INDEX, text_field="teksti", limit=limit, offset=offset, must=[clause], filters=filters, exact_total=True)
    return render_search("Voudintilit", keyword, result, offset, limit, _render_hit, notes)


@mcp.tool(name="voudintilit_get_page", annotations={"title": "Voudintilit - sivu", "readOnlyHint": True}, description=TOOLS["voudintilit_get_page"])
@safe_tool
async def voudintilit_get_page(page_id: PageId) -> str:
    page = await get_page(INDEX, page_id)
    if page is None:
        return page_not_found(page_id, "voudintilit_search")
    lines = [
        f"--- {_page_label(page)} ---",
        f"Collection: {page.get('aineistokokonaisuus', '')}",
        f"Page id: {page['id']}",
        f"Previous page id: {page['previous_page_id'] or '(none)'}",
        f"Next page id: {page['next_page_id'] or '(none)'}",
    ]
    lines += astia_lines(page)
    return "\n".join([*lines, "", page.get("teksti", "").strip() or "(empty page)"])
