"""1.1 Streamable HTTP client — ClientSession.

The server must ALREADY run. The client knows only a URL.

`streamable_http_client()` yields the same (read, write) stream pair as
`stdio_client()`. Everything below the `async with` line is identical.

    uv run python server.py --http      # terminal 1
    uv run python client_http.py        # terminal 2

Pass a URL to reach the mounted app instead:

    uv run python app.py                                          # terminal 1
    uv run python client_http.py http://127.0.0.1:8006/api/mcp    # terminal 2
"""

import asyncio
import sys

from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8003/mcp"


async def call(session: ClientSession, name: str, args: dict) -> str:
    return (await session.call_tool(name, args)).content[0].text


async def main() -> None:
    print("transport: Streamable HTTP", URL)

    async with streamable_http_client(URL) as (read, write):
        async with ClientSession(read, write) as session:
            session.adopt(await session.discover())
            tools = await session.list_tools()
            print("tools:", [t.name for t in tools.tools])
            print("add(2, 3) =", await call(session, "add", {"a": 2, "b": 3}))
            pid_a = await call(session, "server_pid", {})

    # A second client reaches the same server process.
    async with streamable_http_client(URL) as (read, write):
        async with ClientSession(read, write) as session:
            session.adopt(await session.discover())
            pid_b = await call(session, "server_pid", {})

    print("client A -> server pid", pid_a)
    print("client B -> server pid", pid_b)
    print("same server process:", pid_a == pid_b)


if __name__ == "__main__":
    asyncio.run(main())
