"""6.1 Stateless core — the handle pattern.

There is no session. If you need state across calls, MINT A HANDLE and let the
model pass it back as an ordinary tool argument (SEP-2567).

Run over Streamable HTTP so you can watch the wire with curl:
    uv run python server.py            # http://127.0.0.1:8010/mcp
"""

import secrets
import time

from mcp.server import MCPServer
from pydantic import BaseModel

server = MCPServer("stateless-core", instructions="Demonstrates server-minted handles.")


# NOTE: a bare `-> dict` return annotation produces NO outputSchema, and then
# `result.structured_content` is None. Declare a model to get structured output.
class BasketHandle(BaseModel):
    basket_id: str


class BasketState(BaseModel):
    basket_id: str
    items: list[str]


class Receipt(BaseModel):
    checked_out: list[str]

# Application state lives in the SERVER PROCESS, keyed by an opaque handle.
# The PROTOCOL is stateless; the APPLICATION is not.
BASKETS: dict[str, dict] = {}
TTL_SECONDS = 900


def _sweep() -> None:
    now = time.time()
    for k, v in list(BASKETS.items()):
        if now - v["touched"] > TTL_SECONDS:
            del BASKETS[k]


def _get(basket_id: str) -> dict:
    _sweep()
    basket = BASKETS.get(basket_id)
    if basket is None:
        # Fail LEGIBLY so the model can recover on its own.
        raise ValueError(
            f"basket {basket_id} has expired or does not exist; call create_basket again"
        )
    basket["touched"] = time.time()
    return basket


@server.tool()
def create_basket() -> BasketHandle:
    """Create a shopping basket and return its handle. Baskets expire after 15 minutes idle."""
    # Opaque + high entropy. NOT "basket_user42_2026-08-11".
    basket_id = "bsk_" + secrets.token_urlsafe(16)
    BASKETS[basket_id] = {"items": [], "touched": time.time()}
    return BasketHandle(basket_id=basket_id)


@server.tool()
def add_item(basket_id: str, sku: str) -> BasketState:
    """Add an item to a basket."""
    basket = _get(basket_id)
    basket["items"].append(sku)
    return BasketState(basket_id=basket_id, items=basket["items"])


@server.tool()
def checkout(basket_id: str) -> Receipt:
    """Check out a basket and destroy the handle."""
    basket = _get(basket_id)
    items = basket["items"]
    del BASKETS[basket_id]          # explicit destroy — do not rely on session end
    return Receipt(checked_out=items)


if __name__ == "__main__":
    server.run(transport="streamable-http", host="127.0.0.1", port=8010)
