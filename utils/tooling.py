"""Small shared pieces of the tool layer: argument checks, error handling, result text."""

import functools
import logging
import re
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit, urlunsplit

logger = logging.getLogger("ka_mcp")

DEFAULT_LIMIT = 20
MAX_LIMIT = 50
MAX_WINDOW = 10_000  # Elasticsearch refuses size above this


class UserError(ValueError):
    """A mistake in the caller's arguments. The message is written for the model, so it is returned as is."""


def to_int(value: Any) -> int:
    """An int from whatever the index holds (1443, '0016', None, ...); 0 when there is none."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def clip(text: Any, limit: int = 300) -> str:
    """One line of at most `limit` characters."""
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def snippet(hit: dict, text_field: str) -> str:
    """The highlighted fragments of a hit, or the start of its text when nothing was highlighted."""
    if hit.get("snippets"):
        return " … ".join(clip(s, 260) for s in hit["snippets"])
    return clip(hit.get(text_field, ""), 260)


def astia_link(url: str) -> str:
    """An Astia link in its correct form, which is the only form the model should ever see and so repeat.

    Many tuomiokirjat links in the index read 'uusiastia//viewer' (a doubled slash, most likely a base URL ending in '/' joined to
    '/viewer'). The viewer accepts it, but a model that sees it may 'correct' it into something that does not work. A repeated
    slash in the path is collapsed; the scheme's '//', the query string and everything else are left exactly as they are.
    """
    parts = urlsplit(str(url).strip())
    return urlunsplit(parts._replace(path=re.sub(r"/{2,}", "/", parts.path)))


def astia_lines(hit: dict) -> list[str]:
    """The 'Astia: <link>' line of a hit, or nothing when the hit has no link."""
    return [f"Astia: {astia_link(hit['url'])}"] if hit.get("url") else []


def years(start: Any, end: Any) -> str:
    """'1443', '1443-1450' or '' - 0 and missing both mean unknown."""
    start, end = to_int(start), to_int(end)
    if start and end and end != start:
        return f"{start}-{end}"
    return str(start or end or "")


def check_search_args(keyword: str, limit: int, offset: int, year_min: int | None = None, year_max: int | None = None) -> None:
    if not keyword or not keyword.strip():
        raise UserError("keyword must not be empty.")
    if offset + limit > MAX_WINDOW:
        raise UserError(f"Results beyond position {MAX_WINDOW:,} cannot be paged to. Narrow the search with filters or a year range instead of raising offset.")
    if year_min is not None and year_max is not None and year_min > year_max:
        raise UserError(f"year_min ({year_min}) is after year_max ({year_max}).")

def page_not_found(page_id: str, search_tool: str) -> str:
    """The answer when a page id matches nothing. The usual cause is a page NUMBER passed where the id of a search hit belongs."""
    return (f"No page with id '{page_id}'. A page id is the 'Page id:' line of a {search_tool} hit, copied exactly; "
            "a page number is not an id. Search first, then pass the id.")

def safe_tool(fn: Callable) -> Callable:
    """Turn every failure into text the model can act on, and log one line per call.

    UserError messages are written for the caller; anything else is logged in full
    and answered with a generic message, so internals never reach the client.
    """

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> str:
        asked = " ".join(f"{k}={v!r}" for k, v in kwargs.items() if v is not None)
        start = time.perf_counter()
        outcome = "cancelled"
        try:
            result = await fn(*args, **kwargs)
            outcome = "ok"
            return result
        except UserError as exc:
            outcome = f"rejected: {exc}"
            return f"Error: {exc}"
        except Exception:
            outcome, error = "failed", type(exc).__name__
            logger.error("%s failed: %s", fn.__name__, type(exc).__name__)
            return "Error: the search failed on the server. Try again, or narrow the query."
        finally:
            logger.info("%s %s -> %s in %d ms", fn.__name__, asked, outcome, (time.perf_counter() - start) * 1000)

    return wrapper


def render_search(label: str, keyword: str, result: dict, offset: int, limit: int, render_hit: Callable[[dict], list[str]], notes: list[str]) -> str:
    """The text of one page of results: header, hits, paging hint, then any notes."""
    total, shown = result["total"], len(result["hits"])
    if not shown:
        head = f"No more {label} results for '{keyword}' at offset {offset} (total {total:,})." if offset else f"No {label} results for '{keyword}'."
        return "\n".join([head, *notes])

    floor = "+" if result["total_is_floor"] else ""
    lines = [f"{label} results for '{keyword}': {offset + 1}-{offset + shown} of {total:,}{floor}", ""]
    for hit in result["hits"]:
        lines += render_hit(hit)
        lines.append("")
    if offset + limit < total:
        lines.append(f"More results: offset={offset + limit}.")
    if result["total_is_floor"]:
        lines.append("More than 10,000 matches, so the total is a floor. Narrow with the filters or a year range to make it mean something.")
    if result.get("timed_out"):
        lines.append("The search timed out, so these results are partial. Narrow the query.")
    return "\n".join([*lines, *notes])