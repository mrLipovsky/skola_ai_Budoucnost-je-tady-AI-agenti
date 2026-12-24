"""1.1 Mount the server inside your own Starlette app — FastMCP.

A real service already has a web app. MCP becomes one more route in it:

    /healthz    your own route
    /api/mcp    the MCP endpoint

    uv run python app.py                                          # terminal 1
    uv run python client_http.py http://127.0.0.1:8004/api/mcp    # terminal 2
    curl http://127.0.0.1:8004/healthz                            # -> ok
"""

import uvicorn
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Mount, Route

from server import mcp


async def healthz(request):
    return PlainTextResponse("ok")


mcp_app = mcp.http_app(path="/mcp")

app = Starlette(
    routes=[
        Route("/healthz", healthz),
        Mount("/api", app=mcp_app),
    ],
    # A mounted app's lifespan does NOT run on its own. Pass it up, or the MCP
    # session manager never starts and every MCP request fails.
    lifespan=mcp_app.lifespan,
)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8004, log_level="warning")
