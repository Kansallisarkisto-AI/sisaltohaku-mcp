"""A short hash of everything the model is shown, so an evaluation run can say which version of the prompts it ran against."""

import hashlib
import json
from typing import Any

from fastmcp import Client


async def prompt_fingerprint(mcp: Any) -> dict[str, Any]:
    """The hash of the server instructions, tool descriptions and parameter docs as a client receives them, and their size.

    Logged at startup and reported by /ready. Sizes are rough tokens: characters / 4.
    """
    async with Client(mcp) as client:
        tools = sorted(await client.list_tools(), key=lambda tool: tool.name)
    shown = {"instructions": mcp.instructions, "tools": [{"name": t.name, "description": t.description, "parameters": t.inputSchema} for t in tools]}
    payload = json.dumps(shown, sort_keys=True, ensure_ascii=False)
    return {"version": hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12], "characters": len(payload), "approx_tokens": len(payload) // 4}