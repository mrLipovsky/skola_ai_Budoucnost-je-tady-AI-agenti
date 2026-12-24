"""1.6 client — official Client.

IMPORTANT (2026-07-28): log delivery is OPT-IN per request.
A server only emits notifications/message for requests carrying
`io.modelcontextprotocol/logLevel` in _meta. Setting `log_level=` on the
client stamps that on every request. A logging_callback ALONE receives nothing.
"""

import asyncio
import sys

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client


async def logging_callback(params) -> None:
    print(f"  [log/{params.level}] {params.data}")


async def progress_callback(progress: float, total: float | None, message: str | None) -> None:
    print(f"  [progress] {progress}/{total}")


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with Client(
        stdio_client(params),
        logging_callback=logging_callback,
        log_level="info",  # <- the opt-in that makes logs arrive
    ) as client:
        print("calling index_catalogue:")
        result = await client.call_tool(
            "index_catalogue", {"count": 3}, progress_callback=progress_callback
        )
        print("result ->", result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
