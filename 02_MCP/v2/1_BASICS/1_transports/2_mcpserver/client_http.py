"""1.1 Streamable HTTP client — official Client.

The server must ALREADY run. The client knows only a URL.

    uv run python server.py --http      # terminal 1
    uv run python client_http.py        # terminal 2

Pass a URL to reach the mounted app instead:

    uv run python app.py                                          # terminal 1
    uv run python client_http.py http://127.0.0.1:8005/api/mcp    # terminal 2
"""

import asyncio
import sys

from mcp.client import Client

# A URL string makes Client pick the Streamable HTTP transport.
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8002/mcp"


async def main() -> None:
    print("transport: Streamable HTTP", URL)

    async with Client(URL) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])
        print("add(2, 3) =", (await client.call_tool("add", {"a": 2, "b": 3})).content[0].text)
        pid_a = (await client.call_tool("server_pid", {})).content[0].text

    # A second client reaches the same server process.
    async with Client(URL) as client:
        pid_b = (await client.call_tool("server_pid", {})).content[0].text

    print("client A -> server pid", pid_a)
    print("client B -> server pid", pid_b)
    print("same server process:", pid_a == pid_b)


if __name__ == "__main__":
    asyncio.run(main())
