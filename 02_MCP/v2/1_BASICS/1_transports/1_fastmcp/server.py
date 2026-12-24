"""1.1 Transports — FastMCP.

One server, two transports. Only the `run()` call changes.

    uv run python server.py            # stdio: a client starts this process
    uv run python server.py --http     # Streamable HTTP: http://127.0.0.1:8001/mcp

`server_pid` shows which process answers: over stdio every client starts its
own server, over HTTP every client reaches the same one.
"""

import os
import sys

from fastmcp import FastMCP

mcp = FastMCP("transports-fastmcp")


@mcp.tool
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


@mcp.tool
def server_pid() -> int:
    """Return the process id of the server that answers."""
    return os.getpid()


if __name__ == "__main__":
    if "--http" in sys.argv:
        # A long-running process. Clients connect to its URL.
        mcp.run(transport="http", host="127.0.0.1", port=8001, show_banner=False)
    else:
        # stdin/stdout ARE the connection: never print() to stdout here.
        mcp.run(transport="stdio", show_banner=False)
