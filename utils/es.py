"""
Everything that talks to Elasticsearch: the client, small query builders, search, get-by-id.
The three corpora are plain indices on one cluster; nothing in this file is specific to one of them.
"""

import os
import re
from typing import Any
from dotenv import load_dotenv

from elasticsearch import AsyncElasticsearch, NotFoundError

from utils.tooling import MAX_WINDOW, UserError, to_int

_client: AsyncElasticsearch | None = None

load_dotenv()

# Constants
ES_HOST = os.getenv("ES_URL")
ES_API_KEY = os.getenv("ES_API_KEY")
print(f"ES_HOST: {ES_HOST}", flush=True)

def client() -> AsyncElasticsearch:
    """One client for the whole process."""
    global _client
    if _client is None:
        _client = AsyncElasticsearch(ES_HOST, api_key=ES_API_KEY, request_timeout=30)
    return _client


# --- the keyword syntax the tools offer ---------------------------------------------------------

_TOKEN = re.compile(r'"[^"]*"|\S+')
MIN_PREFIX = 3


def parse_keyword(keyword: str, fuzzy: int = 0) -> tuple[str, list[str]]:
    """Translate the tools' keyword syntax into an Elasticsearch simple_query_string.

    Tool syntax:  words (all must match) · "exact phrase" · trailing * = prefix · a|b = alternatives.

    The one real translation is for alternatives. In simple_query_string a space binds tighter
    than |, so 'lepros* reval*|reual*' would mean (lepros* AND reval*) OR reual*. Each group of
    alternatives is wrapped in parentheses to get the intended lepros* AND (reval* OR reual*).
    """
    parts: list[str] = []
    notes: list[str] = []
    for token in _TOKEN.findall(keyword):
        if token.startswith('"'):
            parts.append(token)
            if fuzzy and "fuzzy is not applied to quoted phrases." not in notes:
                notes.append("fuzzy is not applied to quoted phrases.")
            continue
        alternatives = [a for a in token.split("|") if a]
        for alt in alternatives:
            if alt.endswith("*") and len(alt.rstrip("*")) < MIN_PREFIX:
                raise UserError(f"a prefix needs at least {MIN_PREFIX} letters before the * (got '{alt}').")
        alternatives = [a if (not fuzzy or a.endswith("*")) else f"{a}~{fuzzy}" for a in alternatives]
        if len(alternatives) == 1:
            parts.append(alternatives[0])
        elif alternatives:
            parts.append("(" + "|".join(alternatives) + ")")
    return " ".join(parts), notes


def keyword_clause(keyword: str, fields: list[str], *, match_all: bool = True, fuzzy: int = 0) -> tuple[dict, list[str]]:
    query, notes = parse_keyword(keyword, fuzzy)
    if not query:
        raise UserError("keyword has no searchable words.")
    clause = {"simple_query_string": {"query": query, "fields": fields, "default_operator": "and" if match_all else "or"}}
    return clause, notes


# --- filters ------------------------------------------------------------------------------------


def exact(field: str, value: Any) -> dict:
    return {"term": {field: value}}


def contains(field: str, value: str) -> dict:
    """Case-insensitive substring match on a keyword field."""
    escaped = re.sub(r"([\\*?])", r"\\\1", value.strip())
    return {"wildcard": {field: {"value": f"*{escaped}*", "case_insensitive": True}}}


def year_overlap(start_field: str, end_field: str, year_min: int | None, year_max: int | None) -> list[dict]:
    """Filters keeping documents whose [start, end] interval overlaps [year_min, year_max].

    An end year of 0 or none means "no end recorded": the document is then a single year, its
    start. Documents with no start year are left out whenever a year filter is set.
    """
    if year_min is None and year_max is None:
        return []
    clauses: list[dict] = [{"range": {start_field: {"gt": 0}}}]
    if year_max is not None:
        clauses.append({"range": {start_field: {"lte": year_max}}})
    if year_min is not None:
        ends_after = {"range": {end_field: {"gte": year_min}}}
        single_year = {"bool": {"filter": [{"range": {start_field: {"gte": year_min}}}], "must_not": [{"range": {end_field: {"gt": 0}}}]}}
        clauses.append({"bool": {"should": [ends_after, single_year], "minimum_should_match": 1}})
    return clauses


# --- running queries ----------------------------------------------------------------------------


async def search(
    index: str,
    *,
    text_field: str,
    limit: int,
    offset: int = 0,
    must: list[dict] | None = None,
    filters: list[dict] | None = None,
    exact_total: bool = False,
) -> dict[str, Any]:
    """One page of hits plus the total. `exact_total` counts every match; otherwise the count stops at 10,000."""
    response = await client().search(
        index=index,
        query={"bool": {"must": must or [{"match_all": {}}], "filter": filters or []}},
        from_=offset,
        size=limit,
        track_total_hits=True if exact_total else MAX_WINDOW,
        highlight={"fields": {text_field: {"fragment_size": 200, "number_of_fragments": 2}}, "pre_tags": ["«"], "post_tags": ["»"]},
        timeout="20s",
    )
    total = response["hits"]["total"]
    return {
        "total": total["value"],
        "total_is_floor": total["relation"] == "gte",
        "timed_out": bool(response.get("timed_out")),
        "hits": [{"id": hit["_id"], **hit["_source"], "snippets": hit.get("highlight", {}).get(text_field, [])} for hit in response["hits"]["hits"]],
    }


async def get_by_id(index: str, doc_id: str) -> dict[str, Any] | None:
    """One document by its Elasticsearch id, or None."""
    if not doc_id or len(doc_id) > 64:
        return None
    try:
        response = await client().get(index=index, id=doc_id)
    except NotFoundError:
        return None
    return {"id": response["_id"], **response["_source"]}


async def get_page(index: str, page_id: str) -> dict[str, Any] | None:
    """A page of a page-per-document corpus, plus the ids of the pages either side of it.

    The neighbours are the nearest pages that exist in the same volume (ay_id), not page ± 1:
    some volumes have gaps.
    """
    page = await get_by_id(index, page_id.strip() if isinstance(page_id, str) else "")
    if page is None:
        return None
    page["previous_page_id"] = page["next_page_id"] = None
    volume, number = page.get("ay_id"), to_int(page.get("file_id"))
    if volume is not None and number:
        response = await client().search(index=index, query={"term": {"ay_id": volume}}, source=["file_id"], size=MAX_WINDOW, track_total_hits=False)
        pages = sorted((to_int(h["_source"].get("file_id")), h["_id"]) for h in response["hits"]["hits"])
        earlier = [pid for n, pid in pages if 0 < n < number]
        later = [pid for n, pid in pages if n > number]
        page["previous_page_id"] = earlier[-1] if earlier else None
        page["next_page_id"] = later[0] if later else None
    return page
