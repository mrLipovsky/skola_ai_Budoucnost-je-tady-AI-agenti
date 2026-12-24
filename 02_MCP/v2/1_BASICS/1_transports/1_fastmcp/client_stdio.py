"""1.1 stdio client — FastMCP.

The client STARTS the server: it spawns `python server.py` as a child process
and talks over its stdin/stdout. No port, no URL, nothing to start first.

    uv run python client_stdio.py
"""

import asyncio

from fastmcp import Client

# A .py path makes FastMCP pick the stdio transport.
SERVER = "server.py"


async def main() -> None:
    print("transport: stdio (the client spawns python server.py)")

    async with Client(SERVER) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools])
        print("add(2, 3) =", (await client.call_tool("add", {"a": 2, "b": 3})).data)
        pid_a = (await client.call_tool("server_pid", {})).data

    # A second client spawns a second server process.
    async with Client(SERVER) as client:
        pid_b = (await client.call_tool("server_pid", {})).data

    print("client A -> server pid", pid_a)
    print("client B -> server pid", pid_b)
    print("same server process:", pid_a == pid_b)


if __name__ == "__main__":
    asyncio.run(main())
