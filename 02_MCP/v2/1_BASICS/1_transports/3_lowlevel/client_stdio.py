"""1.1 stdio client — ClientSession.

The client STARTS the server: it spawns `python server.py` as a child process
and talks over its stdin/stdout. No port, no URL, nothing to start first.

`stdio_client()` yields a (read, write) stream pair. ClientSession does not
care where the streams come from.

    uv run python client_stdio.py
"""

import asyncio
import sys

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

# The command line the client runs to start the server.
PARAMS = StdioServerParameters(command=sys.executable, args=["server.py"])


async def call(session: ClientSession, name: str, args: dict) -> str:
    return (await session.call_tool(name, args)).content[0].text


async def main() -> None:
    print("transport: stdio (the client spawns python server.py)")

    async with stdio_client(PARAMS) as (read, write):
        async with ClientSession(read, write) as session:
            session.adopt(await session.discover())
            tools = await session.list_tools()
            print("tools:", [t.name for t in tools.tools])
            print("add(2, 3) =", await call(session, "add", {"a": 2, "b": 3}))
            pid_a = await call(session, "server_pid", {})

    # A second client spawns a second server process.
    async with stdio_client(PARAMS) as (read, write):
        async with ClientSession(read, write) as session:
            session.adopt(await session.discover())
            pid_b = await call(session, "server_pid", {})

    print("client A -> server pid", pid_a)
    print("client B -> server pid", pid_b)
    print("same server process:", pid_a == pid_b)


if __name__ == "__main__":
    asyncio.run(main())
