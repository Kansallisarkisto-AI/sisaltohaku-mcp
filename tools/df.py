"""Diplomatarium Fennicum: df_search and df_get_charter. What the model reads about it is in prompts.py."""

from typing import Annotated

from pydantic import Field

from server import mcp
from utils.es import contains, exact, keyword_clause, search, year_overlap
from utils.params import Fuzzy, Keyword, Limit, MatchAll, Offset, ResearchContext, YearMax, YearMin
from prompts import TOOLS
from utils.tooling import DEFAULT_LIMIT, check_search_args, render_search, safe_tool, snippet, years

INDEX = "df"
UNIT = "charters"  # what one document is
YEAR_FIELDS = ("dating_start_year", "dating_end_year")  # (start, end): describe_collections reports the dated range from these
# What the index must contain for this module to work: checked against the real cluster by tests/test_integration.py
REQUIRES = {
    "keyword": ["df", "language", "issuingplace", "issuingplacecountry", "transcript"],  # need a .keyword subfield: filters match on it
    "numeric": ["dating_start_year", "dating_end_year"],
    "text": ["transcript", "indexterm"],
}
# What describe_collections reads live from the index, so none of it is written into the prompts:
LISTED_VALUES = {"language": "language.keyword"}  # {label: keyword field}: its values, with counts
COUNT_MISSING = {"transcript": "transcript", "place of issue": "issuingplace", "language": "language"}  # {label: field}: documents with no value
SEARCH_FIELDS = ["transcript", "indexterm", "issuingplace", "issuingplacecountry"]  # the catalogue fields are searchable too
LINK = "https://df.kansallisarkisto.fi/document/{number}"


def _place(hit: dict) -> str:
    return ", ".join(p for p in (hit.get("issuingplace"), hit.get("issuingplacecountry")) if p)


def _header(hit: dict) -> list[str]:
    number = hit.get("df", "")
    lines = [f"--- DF {number} ---"]
    for label, value in (("Dated", years(hit.get("dating_start_year"), hit.get("dating_end_year"))), ("Issued at", _place(hit)), ("Language", hit.get("language")), ("Index term", hit.get("indexterm"))):
        if value:
            lines.append(f"{label}: {value}")
    lines.append(f"Link: {LINK.format(number=number)}")
    return lines


def _render_hit(hit: dict) -> list[str]:
    text = snippet(hit, "transcript")
    return [*_header(hit), f"Text: {text}" if text else "Text: (catalogued, not transcribed)"]


def _issuingplace_note(place: str) -> str:
    return (
        f"issuingplace='{place}' matches the recorded place of ISSUE only: charters with no recorded place and charters ABOUT the place "
        "that were issued elsewhere are left out. To find charters that mention it, search its period spelling as a keyword, with a trailing * to catch variant endings."
    )


@mcp.tool(name="df_search", annotations={"title": "Diplomatarium Fennicum - haku", "readOnlyHint": True}, description=TOOLS["df_search"])
@safe_tool
async def df_search(
    keyword: Keyword,
    offset: Offset = 0,
    limit: Limit = DEFAULT_LIMIT,
    language: Annotated[
        str | None,
        Field(
            description=(
                "Exact language label, in unaccented Finnish ('venaja', not 'venäjä'); describe_collections lists the labels in the index. "
                "Compound labels such as 'latina, ruotsi' do not match 'latina'; charters with no recorded language are excluded when this is set."
            )
        ),
    ] = None,
    issuingplace: Annotated[
        str | None,
        Field(
            description=(
                "Place of ISSUE, a case-insensitive substring of its historical form (e.g. 'Åbo', 'Viborg'). Places outside the Swedish realm use their "
                "MODERN name ('Tallinn', 'Gdansk', 'Tartu'), not 'Reval', 'Danzig', 'Dorpat'. Charters with no recorded place are excluded when this is set."
            )
        ),
    ] = None,
    country: Annotated[str | None, Field(description="Country of issue as a Finnish label, case-insensitive substring: 'Suomi' (Finland), 'Ruotsi' (Sweden), 'Italia'.")] = None,
    year_min: YearMin = None,
    year_max: YearMax = None,
    match_all: MatchAll = True,
    fuzzy: Fuzzy = 0,
    research_context: ResearchContext = None,
) -> str:
    check_search_args(keyword, limit, offset, year_min, year_max)
    clause, notes = keyword_clause(keyword, SEARCH_FIELDS, match_all=match_all, fuzzy=fuzzy)
    filters = [
        *([exact("language.keyword", language.strip())] if language else []),
        *([contains("issuingplace.keyword", issuingplace)] if issuingplace else []),
        *([contains("issuingplacecountry.keyword", country)] if country else []),
        *year_overlap("dating_start_year", "dating_end_year", year_min, year_max),
    ]
    result = await search(INDEX, text_field="transcript", limit=limit, offset=offset, must=[clause], filters=filters, exact_total=True)
    if issuingplace:
        notes.append(_issuingplace_note(issuingplace))
    return render_search("Diplomatarium Fennicum", keyword, result, offset, limit, _render_hit, notes)


@mcp.tool(name="df_get_charter", annotations={"title": "Diplomatarium Fennicum – asiakirja", "readOnlyHint": True}, description=TOOLS["df_get_charter"])
@safe_tool
async def df_get_charter(df_number: Annotated[int, Field(ge=1, description="The DF number, e.g. 1451 for 'DF 1451'.")]) -> str:
    result = await search(INDEX, text_field="transcript", limit=1, filters=[exact("df.keyword", str(df_number))])
    if not result["hits"]:
        return f"No charter with DF number {df_number}. Numbers have gaps; find one with df_search."
    hit = result["hits"][0]
    transcript = hit.get("transcript", "").strip()
    return "\n".join([*_header(hit), "", transcript or "(This charter is catalogued but has not been transcribed.)"])
