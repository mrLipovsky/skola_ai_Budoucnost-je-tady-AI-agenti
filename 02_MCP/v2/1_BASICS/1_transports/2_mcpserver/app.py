"""1.1 Mount the server inside your own Starlette app — official MCPServer.

A real service already has a web app. MCP becomes one more route in it:

    /healthz    your own route
    /api/mcp    the MCP endpoint

    uv run python app.py                                          # terminal 1
    uv run python client_http.py http://127.0.0.1:8005/api/mcp    # terminal 2
    curl http://127.0.0.1:8005/healthz                            # -> ok
"""

import uvicorn
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Mount, Route

from server import server


async def healthz(request):
    return PlainTextResponse("ok")


# Also creates server.session_manager, which the lifespan below needs.
mcp_app = server.streamable_http_app()

app = Starlette(
    routes=[
        Route("/healthz", healthz),
        Mount("/api", app=mcp_app),
    ],
    # A mounted app's lifespan does NOT run on its own. Start the session
    # manager here, or every MCP request fails.
    lifespan=lambda app: server.session_manager.run(),
)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8005, log_level="warning")
