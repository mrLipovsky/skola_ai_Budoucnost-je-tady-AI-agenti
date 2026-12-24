"""6.6 client — start a job, then POLL tasks/get until it finishes.

Polling is the 2026-07-28 design. The old blocking `tasks/result` is gone,
precisely because a stateless server cannot hold a request open waiting for
work to finish.

⚠️ THE INTERESTING PART is what a hand-rolled request must carry.

Because the protocol is stateless, EVERY request must include the envelope in
`params._meta`:

    io.modelcontextprotocol/protocolVersion
    io.modelcontextprotocol/clientCapabilities

The high-level helpers (`call_tool`, `list_tools`, …) stamp these for you.
Call an extension method by hand and you must do it yourself, or the server
rejects the request:

    MCPError: params._meta is missing the required envelope key(s):
              io.modelcontextprotocol/protocolVersion,
              io.modelcontextprotocol/clientCapabilities

That single error is the clearest demonstration in this whole chapter of what
"stateless" actually means: there is no session holding your identity, so it
travels with every call.
"""

import asyncio
import sys

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp_types import (
    CLIENT_CAPABILITIES_META_KEY,
    PROTOCOL_VERSION_META_KEY,
)


async def tasks_get(client: Client, task_id: str) -> dict:
    """Call the extension method `tasks/get` by hand."""
    envelope = {
        PROTOCOL_VERSION_META_KEY: client.protocol_version,
        CLIENT_CAPABILITIES_META_KEY: {},
    }
    # NOTE: params go over the wire in camelCase — `taskId`, not `task_id`.
    # The server validates against the model's ALIASES.
    return await client.session._dispatcher.send_raw_request(
        "tasks/get",
        {"taskId": task_id, "_meta": envelope},
    )


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with Client(stdio_client(params)) as client:
        # Extensions are advertised through server/discover.
        print("advertised extensions:", client.server_capabilities.extensions)

        started = await client.call_tool("start_report", {"pages": 3})
        task_id = started.structured_content["task_id"]
        print("started task:", task_id)

        # Poll. Each poll is an entirely independent request.
        for attempt in range(20):
            await asyncio.sleep(0.3)
            status = await tasks_get(client, task_id)
            print(
                f"  poll {attempt + 1}: status={status['status']} "
                f"progress={status['progress']}/{status['total']}"
            )
            if status["status"] == "completed":
                print("\nresult ->", status["result"])
                break
        else:
            print("timed out")


if __name__ == "__main__":
    asyncio.run(main())
