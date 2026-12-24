"""6.4 client — open one subscriptions/listen stream and watch events arrive.

Opting in is explicit and per-type. A server MUST NOT push you anything you
did not ask for.
"""

import asyncio

from mcp.client import Client

URL = "http://127.0.0.1:8040/mcp"


async def main() -> None:
    async with Client(URL) as listener:
        async with listener.listen(
            tools_list_changed=True,
            resources_list_changed=True,
            resource_subscriptions=["library://books"],
        ) as subscription:
            print("subscribed; waiting for events...\n")

            async def watch() -> None:
                async for event in subscription:
                    print("  [event]", type(event).__name__, getattr(event, "uri", ""))

            watcher = asyncio.create_task(watch())
            await asyncio.sleep(0.5)

            # A SEPARATE connection mutates the server.
            async with Client(URL) as writer:
                print("writer: add_book('Neuromancer')")
                await writer.call_tool("add_book", {"title": "Neuromancer"})
                await asyncio.sleep(0.5)

                print("writer: announce_new_tool()")
                await writer.call_tool("announce_new_tool", {})
                await asyncio.sleep(0.5)

            watcher.cancel()
            try:
                await watcher
            except asyncio.CancelledError:
                pass

    print("\nstream closed")


if __name__ == "__main__":
    asyncio.run(main())
