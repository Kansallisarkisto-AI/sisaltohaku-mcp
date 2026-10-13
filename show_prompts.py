"""Print what the model is shown, with sizes, and say what is always shown and what only on request.

    python show_prompts.py                 # everything, in the order the model meets it
    python show_prompts.py --sizes         # only the size table
    python show_prompts.py --collections   # only the collection texts: the part the domain experts write
    python show_prompts.py --live          # what describe_collections answers now: the real document numbers, from the index
    python show_prompts.py > prompts.txt   # save it, e.g. to hand to the experts or to compare two versions

The texts live in prompts.py. This reads them the way a client would (through the server), so it also shows the tool parameter
descriptions, which are written next to the code. Nothing here needs Elasticsearch: the live figures that describe_collections
adds at request time are described, not fetched (use --live to see them).
"""

import argparse
import asyncio
import sys

import corpora
import prompts
from fastmcp import Client
from utils.fingerprint import prompt_fingerprint

NOT_SHOWN = {"title", "tools"}  # same rule as tools/overview.py: structure, not text for the model
CLIENT_CAP = 2_048  # Claude Code cuts each tool description and the server instructions here (as its users report; a setting can raise it)


def cap_note(name: str, chars: int) -> str:
    """A note for a size row when the text is longer than the cut some clients apply. Information, not a limit of ours."""
    if (name == "Server instructions" or name.endswith(": description")) and chars > CLIENT_CAP:
        return f"   <- Claude Code cuts everything after {CLIENT_CAP:,} characters ({chars - CLIENT_CAP:,} lost)"
    return ""


def _tokens(chars: int) -> int:
    return chars // 4  # rough: characters / 4, the same estimate as the version stamp


def _label(key: str) -> str:
    return key.replace("_", " ").capitalize()


def _type(prop: dict) -> str:
    if "enum" in prop:
        return "one of " + "/".join(map(str, prop["enum"]))
    if "anyOf" in prop:
        kinds = [_type(option) for option in prop["anyOf"] if option.get("type") != "null"]
        return "/".join(kinds) + ", optional"
    return prop.get("type", "any")


async def _load():
    corpora.load_all()
    from server import mcp

    async with Client(mcp) as client:
        tools = sorted(await client.list_tools(), key=lambda tool: tool.name)
    return mcp, tools, await prompt_fingerprint(mcp)


def _on_request_text(key: str, info: dict) -> list[str]:
    lines = [f"[{key}] {info['title']}   (tools: {', '.join(info['tools'])})"]
    for field, value in info.items():
        if field in NOT_SHOWN:
            continue
        note = "   [ALWAYS shown, in this collection's line in the server instructions]" if field in prompts.ALWAYS_SHOWN else ""
        lines.append(f"  {_label(field)}{note}:\n    {value}")
    return lines


def _on_request_chars() -> int:
    return sum(len(_label(k)) + len(str(v)) for info in prompts.COLLECTIONS.values() for k, v in info.items() if k not in NOT_SHOWN)


async def _describe_all() -> str:
    corpora.load_all()
    from server import mcp

    out = ["WHAT describe_collections ANSWERS NOW, from the index (needs ES_URL and ES_API_KEY; a line says so if it cannot reach it)", ""]
    async with Client(mcp) as client:
        for key in prompts.COLLECTIONS:
            out += [(await client.call_tool("describe_collections", {"collection": key})).content[0].text, ""]
    return "\n".join(out)


def render(mode: str = "full") -> str:
    if mode == "live":
        return asyncio.run(_describe_all())
    mcp, tools, stamp = asyncio.run(_load())
    always = stamp["approx_tokens"]
    on_request = _tokens(_on_request_chars())
    head = (f"PROMPT VERSION {stamp['version']}   |   ~{always:,} tokens ALWAYS shown   |   "
            f"~{on_request:,} tokens ON REQUEST across {len(prompts.COLLECTIONS)} collections")

    if mode == "collections":
        out = [head, "", "WHAT THE ASSISTANT CAN READ ABOUT EACH COLLECTION", "Only the fields marked ALWAYS are in every conversation; the rest is shown when the assistant calls",
               "describe_collections, together with live figures from the index (see --live). Edit these in prompts.py (COLLECTIONS).", ""]
        for key, info in prompts.COLLECTIONS.items():
            out += _on_request_text(key, info) + [""]
        return "\n".join(out).rstrip() + "\n"

    rows = [("Server instructions", len(mcp.instructions), "always")]
    for tool in tools:
        rows.append((f"{tool.name}: description", len(tool.description or ""), "always"))
        rows.append((f"{tool.name}: parameters", len(str(tool.inputSchema)), "always"))
    sizes = ["SIZES", f"  {'what':44s}{'characters':>12s}{'~tokens':>10s}   when"]
    for name, chars, when in rows:
        sizes.append(f"  {name:44s}{chars:>12,}{_tokens(chars):>10,}   {when}{cap_note(name, chars)}")
    for key, info in prompts.COLLECTIONS.items():
        chars = sum(len(_label(k)) + len(str(v)) for k, v in info.items() if k not in NOT_SHOWN)
        sizes.append(f"  {'collection ' + key + ': texts':44s}{chars:>12,}{_tokens(chars):>10,}   on request (description and time period also always)")
    sizes.append(f"  {'TOTAL always shown (as the version stamp counts it)':44s}{stamp['characters']:>12,}{always:>10,}")
    sizes.append("  (Rows are rough, counted without the JSON structure; the total is what the version stamp reports.)")
    if mode == "sizes":
        return "\n".join([head, "", *sizes]) + "\n"

    out = [head, "", "=" * 100, "ALWAYS SHOWN: the model reads this in every conversation", "=" * 100, "",
           f"1. SERVER INSTRUCTIONS ({len(mcp.instructions):,} characters). Some clients do not show these to the model.", "", mcp.instructions, ""]
    for n, tool in enumerate(tools, start=2):
        props = tool.inputSchema.get("properties", {})
        required = set(tool.inputSchema.get("required", []))
        out += ["-" * 100, f"{n}. TOOL {tool.name}   (every client shows tool descriptions)", "", tool.description or "", "", "Parameters:"]
        for name, prop in props.items():
            out.append(f"  {name} ({_type(prop)}{', required' if name in required else ''}): {prop.get('description', '')}")
        out.append("")
    out += ["=" * 100, "ON REQUEST ONLY: shown when the assistant calls describe_collections", "=" * 100,
            "(Live figures are added from Elasticsearch each time: document count, dated range, spread over centuries, missing values, listed values. See --live.)", ""]
    for key, info in prompts.COLLECTIONS.items():
        out += _on_request_text(key, info) + [""]
    out += ["=" * 100, *sizes]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--sizes", action="store_true", help="only the size table")
    group.add_argument("--collections", action="store_true", help="only the collection texts, as the experts edit them")
    group.add_argument("--live", action="store_true", help="what describe_collections answers now, with the real document numbers (needs Elasticsearch)")
    args = parser.parse_args(argv)
    if args.live:
        from dotenv import load_dotenv

        load_dotenv()
    sys.stdout.write(render("sizes" if args.sizes else "collections" if args.collections else "live" if args.live else "full"))
    return 0


if __name__ == "__main__":
    sys.exit(main())