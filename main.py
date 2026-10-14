import os
import asyncio
import logging

import uvicorn
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

import corpora
from server import mcp
from utils.fingerprint import prompt_fingerprint

corpora.load_all() 

def mcp_path() -> str:
    """Where the MCP endpoint is mounted: the environment variable MCP_PATH, normalised to start and end with '/', default /mcp/.

    A second copy of the server can run at another path (for example /mcp-test/) behind the same load balancer: the load balancer
    forwards a path as it is, it does not strip a prefix. /health and /ready stay at the root whatever the path is.
    """
    path = os.getenv("MCP_PATH", "").strip("/")
    return f"/{path}/" if path else "/mcp/"

class AcceptBothSlashes:
    """Answer at /mcp as well as at /mcp/ (or whatever mcp_path() is), without a redirect.

    Claude's connector form removes the trailing slash from the address, so it asks for /mcp. Starlette answers that with a redirect to
    /mcp/, and behind a load balancer the redirect points to http:// instead of https://, which makes Claude fail to connect. Rewriting
    the path inside the server avoids the redirect altogether; the client never notices.
    """

    def __init__(self, app, path: str = "/mcp/"):
        self.app = app
        self.with_slash = "/" + path.strip("/") + "/"
        self.without_slash = self.with_slash.rstrip("/")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] == self.without_slash:
            scope = {**scope, "path": self.with_slash, "raw_path": self.with_slash.encode()}
        await self.app(scope, receive, send)

class HeadMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method == "HEAD":
            return Response(status_code=200)
        return await call_next(request)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")  # without this the per-call log lines are dropped
    prompts = asyncio.run(prompt_fingerprint(mcp))
    logging.getLogger("ka_mcp").info("prompt version %(version)s: %(characters)s characters (~%(approx_tokens)s tokens) of instructions and tool descriptions", prompts)
    print(f"Running mcp server at {mcp_path()} ...", flush=True)
    app = mcp.http_app(path=mcp_path())
    app.add_middleware(AcceptBothSlashes, path=mcp_path())
    app.add_middleware(HeadMiddleware)
    uvicorn.run(app, host="0.0.0.0", port=4201, log_level="info")