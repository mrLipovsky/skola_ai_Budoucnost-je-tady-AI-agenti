"""Peak & Trail - the shop's own MCP server (a "storefront MCP").

This is the part the SHOP owns. In 2026 a shop platform exposes its catalog,
policies and cart through MCP, so any AI agent can sell its products
(Shopify Storefront MCP, Checkout MCP). Our agent in ../backend only connects.

Same FastMCP as in 02_MCP/v2 (fastmcp 4.1). Two ways to run it:
    uv run server.py          # stdio - the terminal agent (../backend/main.py) starts it
    uv run server.py --http   # a URL, http://localhost:8020/mcp - for the web backend and Kubernetes
"""

import json
import os
import sys
from pathlib import Path
from typing import Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_headers
from starlette.requests import Request
from starlette.responses import JSONResponse

mcp = FastMCP("peak-and-trail-store")

PRODUCTS = json.loads((Path(__file__).parent / "products.json").read_text())
BY_SKU = {v["sku"]: (p, v) for p in PRODUCTS for v in p["variants"]}

POLICIES = {
    "shipping": "Free shipping over 100 EUR, otherwise 4.90 EUR. DPD, 2-3 working days to CZ and SK.",
    "returns": (
        "30 days to return unworn items, free return label. Shoes must be clean and "
        "not worn outdoors. Try them on at home on a carpet first."
    ),
    "warranty": "2 years on manufacturing defects (EU law). Normal wear of outsoles is not a defect.",
}

# one cart per shopper. The web backend sends the shopper id in a header, so
# the id comes from code, not from the model. Over stdio there is one shopper.
CARTS: dict[str, list[dict]] = {}


def _cart_items() -> list[dict]:
    shopper = get_http_headers().get("x-shopper-id", "terminal")
    return CARTS.setdefault(shopper, [])

Category = Literal["trail-running-shoes", "hiking-boots", "rain-jackets", "packs", "socks"]


def _summary(p: dict, size_eu: float | None = None) -> dict:
    in_stock = [v for v in p["variants"] if v["stock"] > 0]
    if size_eu:
        in_stock = [v for v in in_stock if v["size_eu"] == size_eu]
    return {
        "product_id": p["id"],
        "name": p["name"],
        "price_eur": p["price_eur"],
        "rating": p["rating"],
        "description": p["description"],
        "colors_in_stock": sorted({v["color"] for v in in_stock}),
    }


@mcp.tool(annotations={"readOnlyHint": True})
def search_products(
    query: str,
    category: Category | None = None,
    max_price_eur: float | None = None,
    size_eu: float | None = None,
) -> list[dict]:
    """Search the catalog. Returns at most 3 products, best match first.

    Args:
        query: What the shopper needs, for example 'muddy trail race'.
        category: Optional product category.
        max_price_eur: Optional budget in EUR.
        size_eu: Optional EU size. Only products in stock in this size are returned.
    """
    words = [w for w in query.lower().split() if len(w) > 2]
    hits = []
    for p in PRODUCTS:
        if category and p["category"] != category:
            continue
        if max_price_eur and p["price_eur"] > max_price_eur:
            continue
        if size_eu and not any(v["size_eu"] == size_eu and v["stock"] for v in p["variants"]):
            continue
        text = " ".join([p["name"], p["description"], *p["tags"]]).lower()
        score = sum(w in text for w in words) + 2 * sum(w in p["tags"] for w in words)
        hits.append((score, p["rating"], p))
    hits.sort(key=lambda h: (h[0], h[1]), reverse=True)
    return [_summary(p, size_eu) for _, _, p in hits[:3]]


@mcp.tool(annotations={"readOnlyHint": True})
def get_product(product_id: str) -> dict:
    """Get one product with all its variants (sku, color, EU size, stock)."""
    for p in PRODUCTS:
        if p["id"] == product_id:
            return p
    raise ToolError(f"No product {product_id}. Use search_products first.")


@mcp.tool(annotations={"readOnlyHint": True})
def get_store_policy(topic: Literal["shipping", "returns", "warranty"]) -> str:
    """Read a store policy. Always use this - never guess a policy."""
    return POLICIES[topic]


@mcp.tool
def add_to_cart(sku: str, quantity: int = 1) -> dict:
    """Put a product variant into the cart. The sku comes from get_product."""
    if sku not in BY_SKU:
        raise ToolError(f"Unknown sku {sku}. Use get_product to see the variants.")
    product, variant = BY_SKU[sku]
    if variant["stock"] < quantity:
        raise ToolError(f"Only {variant['stock']} left of {sku}.")
    _cart_items().append({"sku": sku, "name": product["name"], "color": variant["color"],
                 "size_eu": variant["size_eu"], "quantity": quantity,
                 "price_eur": product["price_eur"]})
    return _cart()


@mcp.tool(annotations={"readOnlyHint": True})
def view_cart() -> dict:
    """Show the cart with the total and the shipping price."""
    return _cart()


def _cart() -> dict:
    items = _cart_items()
    total = sum(i["price_eur"] * i["quantity"] for i in items)
    shipping = 0 if total >= 100 or not items else 4.90
    return {"items": items, "total_eur": total, "shipping_eur": shipping}


# plain HTTP routes next to /mcp - for Kubernetes and the demo, not for the agent


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "carts": len(CARTS)})


@mcp.custom_route("/admin/reset", methods=["POST"])
async def reset(request: Request) -> JSONResponse:
    CARTS.clear()
    return JSONResponse({"reset": True})


if __name__ == "__main__":
    if "--http" in sys.argv:
        # in a container HOST is 0.0.0.0, so other pods can reach it
        mcp.run(transport="http", host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", 8020)), show_banner=False)
    else:
        mcp.run(show_banner=False)
