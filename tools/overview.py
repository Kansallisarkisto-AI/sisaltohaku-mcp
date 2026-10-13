"""describe_collections: what each collection is, in the experts' words, and what the index holds right now.

The experts' text is in prompts.COLLECTIONS. Every key of a collection except title and tools is shown, in the order written, so
adding a key there needs no change here. It costs the model nothing until it asks. Everything about the data itself (counts, dated
range, spread over time, what is missing, the values in a field) is read from Elasticsearch each time, so it cannot go stale.
"""

import logging
from typing import Annotated, Literal

from pydantic import Field

import corpora
import prompts
from server import mcp
from utils import es
from utils.tooling import safe_tool

logger = logging.getLogger("ka_mcp")

TOOLS = ["describe_collections"]
CollectionName = Literal[tuple(corpora.CORPORA)]  # type: ignore[valid-type]
MAX_LISTED = 20  # most values listed per field; a field with more is not a good candidate for LISTED_VALUES
NOT_SHOWN = {"title", "tools"}  # structure, not text for the model: the title and tool names are shown in the heading


def _label(key: str) -> str:
    return key.replace("_", " ").capitalize()  # "content_type" -> "Content type"


def _percent(part: int, total: int) -> str:
    share = 100 * part / total if total else 0
    return f"{share:.1f}%" if 0 < share < 1 else f"{share:.0f}%"


async def _live(module, detail: bool) -> str:
    """The figures that come from the index, so none of them is written into the prompts. Never raises: the experts' text is still
    worth returning without them.

    Always: the count and the dated range. With `detail`: how the dated documents are spread over centuries, how many have no start
    year, how many have no value in the fields the module lists in COUNT_MISSING, and the values (with counts) of the fields it
    lists in LISTED_VALUES.
    """
    start, end = module.YEAR_FIELDS
    listed = getattr(module, "LISTED_VALUES", {})  # {label: keyword field}
    missing = getattr(module, "COUNT_MISSING", {})  # {label: field}
    try:
        client = es.client()
        count = (await client.count(index=module.INDEX))["count"]
        aggs = {"first": {"min": {"field": start}}, "last_start": {"max": {"field": start}}, "last_end": {"max": {"field": end}}}
        if detail:
            aggs["by_century"] = {"histogram": {"field": start, "interval": 100, "min_doc_count": 1}}
            # these two kinds look at the whole index, not only the dated documents the query below selects
            for label, field in listed.items():
                aggs[f"listed_{label}"] = {"global": {}, "aggs": {"values": {"terms": {"field": field, "size": MAX_LISTED}}}}
            for label, field in missing.items():
                # 'no value' is a value that is absent OR an empty string: the exists query counts "" as present, and the index holds many
                no_value = {"bool": {"should": [{"bool": {"must_not": [{"exists": {"field": field}}]}}, {"term": {f"{field}.keyword": ""}}], "minimum_should_match": 1}}
                aggs[f"missing_{label}"] = {"global": {}, "aggs": {"n": {"filter": no_value}}}
        response = await client.search(
            index=module.INDEX,
            size=0,
            track_total_hits=True,
            query={"range": {start: {"gt": 0}}},  # a start year of 0 means 'unknown'
            aggs=aggs,
        )
        found, dated = response["aggregations"], response["hits"]["total"]["value"]
        first, last = found["first"]["value"], max(found["last_start"]["value"] or 0, found["last_end"]["value"] or 0)
        span = f", dated {int(first)}–{int(last)}" if first and last else ""
        lines = [f"In the index now: {count:,} {module.UNIT}{span}."]
        if not detail:
            return lines[0]
        if count > dated:
            lines.append(f"{count - dated:,} have no start year, so a year filter leaves them out.")
        centuries = "; ".join(f"{int(b['key'])}s {b['doc_count']:,}" for b in found.get("by_century", {}).get("buckets", []))
        if centuries:
            lines.append(f"By century of the start year ({module.UNIT}): {centuries}.")
        counts = [f"{label} {found[f'missing_{label}']['n']['doc_count']:,} ({_percent(found[f'missing_{label}']['n']['doc_count'], count)})" for label in missing if f"missing_{label}" in found]
        if counts:
            lines.append(f"No value recorded ({module.UNIT}): {'; '.join(counts)}.")
        for label in listed:
            values = found.get(f"listed_{label}", {}).get("values", {})
            shown = "; ".join(f"{b['key']} ({b['doc_count']:,})" for b in values.get("buckets", []) if b["key"] != "")
            if shown:
                lines.append(f"{label.capitalize()} values in the index ({module.UNIT}): {shown}{' and others' if values.get('sum_other_doc_count') else ''}.")
        return "\n".join(lines)
    except Exception:
        logger.exception("describe_collections: live figures for %s failed", module.INDEX)
        return "Live figures from the index are unavailable right now."


@mcp.tool(name="describe_collections", annotations={"title": "Aineistokatsaus", "readOnlyHint": True}, description=prompts.TOOLS["describe_collections"])
@safe_tool
async def describe_collections(
    collection: Annotated[CollectionName | None, Field(description="One collection, for everything known about it. Leave out for an overview of all.")] = None,
) -> str:
    modules = {module.INDEX: module for module in corpora.corpus_modules()}
    chosen = [modules[collection]] if collection else list(modules.values())
    blocks = []
    for module in chosen:
        info = prompts.COLLECTIONS[module.INDEX]
        lines = [f"--- {info['title']} (collection '{module.INDEX}') ---", f"Tools: {', '.join(info['tools'])}", await _live(module, detail=bool(collection))]
        if collection:
            lines += [f"{_label(key)}: {value}" for key, value in info.items() if key not in NOT_SHOWN]
        else:
            lines.append(f"Description: {info['description']}, {info['time_period']}")
        blocks.append("\n".join(lines))
    footer = "" if collection else "\n\nCall describe_collections(collection=...) for everything known about one collection."
    return "\n\n".join(blocks) + footer