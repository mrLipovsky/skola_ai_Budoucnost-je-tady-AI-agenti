"""6.4 Subscriptions — subscriptions/listen  (new in 2026-07-28).

REPLACES two things at once:
  * the HTTP GET endpoint that used to carry server->client messages
  * resources/subscribe + resources/unsubscribe

Now there is ONE long-lived POST-response stream. The client opts in to the
event types it wants; the server acknowledges and tags every notification with
io.modelcontextprotocol/subscriptionId.

Request-scoped notifications (progress, message) do NOT come down this stream —
they still ride the response stream of the request they belong to.

    uv run python server.py     # http://127.0.0.1:8040/mcp
"""

import json

from mcp.server import MCPServer
from mcp.server.subscriptions import (
    InMemorySubscriptionBus,
    ResourcesListChanged,
    ResourceUpdated,
    ToolsListChanged,
)

bus = InMemorySubscriptionBus()

server = MCPServer(
    "subscriptions-demo",
    instructions="Demonstrates subscriptions/listen.",
    subscriptions=bus,
)

BOOKS: list[str] = ["Dune"]


@server.resource("library://books", mime_type="application/json")
def books() -> str:
    """The current catalogue."""
    return json.dumps(BOOKS)


@server.tool()
async def add_book(title: str) -> str:
    """Add a book and notify every listener."""
    BOOKS.append(title)

    # The catalogue LIST changed...
    await bus.publish(ResourcesListChanged())
    # ...and this specific resource's CONTENT changed.
    await bus.publish(ResourceUpdated(uri="library://books"))
    return f"added {title}"


@server.tool()
async def announce_new_tool() -> str:
    """Pretend the tool catalogue changed."""
    await bus.publish(ToolsListChanged())
    return "tools/list_changed published"


if __name__ == "__main__":
    server.run(transport="streamable-http", host="127.0.0.1", port=8040)
