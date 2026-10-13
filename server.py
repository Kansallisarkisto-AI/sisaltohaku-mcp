from dotenv import load_dotenv
from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from corpora import load_all
from utils.es import client
from prompts import SERVER_INSTRUCTIONS
from utils.fingerprint import prompt_fingerprint

load_dotenv()

# Everything the model reads is in prompts.py.
mcp = FastMCP(name="Sisältöhaku MCP", instructions=SERVER_INSTRUCTIONS)


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request):
    """Liveness: the process is up."""
    return JSONResponse({"status": "ok"})


@mcp.custom_route("/ready", methods=["GET"])
async def ready(request: Request):
    """Readiness: Elasticsearch answers for every corpus. Reports document counts and the version of the prompts in use."""
    try:
        counts = {module.INDEX: (await client().count(index=module.INDEX))["count"] for module in load_all()}
    except Exception as exc:
        return JSONResponse({"status": "not ready", "reason": type(exc).__name__}, status_code=503)
    return JSONResponse({"status": "ready", "documents": counts, "prompts": await prompt_fingerprint(mcp)})