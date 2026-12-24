"""1.6 client — receive logs and progress."""

import asyncio

from fastmcp import Client


async def log_handler(message) -> None:
    print(f"  [log/{message.level}] {message.data}")


async def progress_handler(progress: float, total: float | None, message: str | None) -> None:
    print(f"  [progress] {progress}/{total}")


async def main() -> None:
    async with Client(
        "server.py", log_handler=log_handler, progress_handler=progress_handler
    ) as client:
        print("calling index_catalogue:")
        result = await client.call_tool("index_catalogue", {"count": 3})
        print("result ->", result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
