"""1.6 client — ClientSession with a progress callback."""

import asyncio
import sys

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def progress_callback(progress: float, total: float | None, message: str | None) -> None:
    print(f"  [progress] {progress}/{total}")


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            session.adopt(await session.discover())

            print("calling index_catalogue:")
            result = await session.call_tool(
                "index_catalogue", {"count": 3}, progress_callback=progress_callback
            )
            print("result ->", result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
