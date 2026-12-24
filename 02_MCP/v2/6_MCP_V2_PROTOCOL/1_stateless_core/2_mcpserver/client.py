"""6.1 client — two independent baskets, proving there is no session.

Each call is a standalone HTTP request. State is carried ONLY by the handle.
"""

import asyncio

from mcp.client import Client

URL = "http://127.0.0.1:8010/mcp"


async def main() -> None:
    # NOTE: a brand-new Client for every call — no shared session anywhere.
    async with Client(URL) as c:
        a = (await c.call_tool("create_basket", {})).structured_content["basket_id"]
    async with Client(URL) as c:
        b = (await c.call_tool("create_basket", {})).structured_content["basket_id"]

    print("basket A:", a)
    print("basket B:", b)

    # Interleave the two baskets across separate connections.
    for basket, sku in ((a, "shoes"), (b, "hat"), (a, "socks")):
        async with Client(URL) as c:
            r = await c.call_tool("add_item", {"basket_id": basket, "sku": sku})
            print(f"  add {sku:6} -> {r.structured_content['items']}")

    async with Client(URL) as c:
        print("checkout A ->", (await c.call_tool("checkout", {"basket_id": a})).structured_content)
    async with Client(URL) as c:
        print("checkout B ->", (await c.call_tool("checkout", {"basket_id": b})).structured_content)

    # A destroyed handle fails legibly.
    async with Client(URL) as c:
        bad = await c.call_tool("add_item", {"basket_id": a, "sku": "ghost"})
        print("reuse dead handle -> is_error:", bad.is_error)
        print(" ", bad.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
