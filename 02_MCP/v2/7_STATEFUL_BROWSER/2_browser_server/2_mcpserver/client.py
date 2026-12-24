"""7.2 client — drive TWO browsers at once over a stateless protocol.

Every call below opens its OWN connection. There is no session, no sticky
routing, nothing shared but the handle string itself.

The payoff: two independent browsers, interleaved. Under the old
session-scoped model this was impossible — one connection meant one browser.

Uses offline `data:` URLs so the lesson needs no network.
"""

import asyncio

from mcp.client import Client

URL = "http://127.0.0.1:8020/mcp"

PAGE_A = (
    "data:text/html,<title>Library A</title>"
    "<h1>Alpha</h1><button id=go onclick=\"document.title='Alpha clicked'\">go</button>"
)
PAGE_B = (
    "data:text/html,<title>Library B</title>"
    "<h1>Beta</h1><button id=go onclick=\"document.title='Beta clicked'\">go</button>"
)


async def call(tool: str, args: dict):
    """One tool call = one fresh connection. Deliberately wasteful, to prove the point."""
    async with Client(URL) as client:
        return await client.call_tool(tool, args)


async def main() -> None:
    # --- launch two independent browsers -------------------------------
    a = (await call("launch_browser", {})).structured_content["browser_id"]
    b = (await call("launch_browser", {})).structured_content["browser_id"]
    print("browser A:", a)
    print("browser B:", b)

    # --- interleave work across both, one connection per call ----------
    print("\ninterleaved navigation:")
    for handle, page, label in ((a, PAGE_A, "A"), (b, PAGE_B, "B")):
        state = (await call("navigate", {"browser_id": handle, "url": page})).structured_content
        print(f"  {label} title -> {state['title']}")

    print("\ninterleaved clicks (state persists between calls):")
    for handle, label in ((a, "A"), (b, "B")):
        state = (await call("click", {"browser_id": handle, "selector": "#go"})).structured_content
        print(f"  {label} title -> {state['title']}")

    # --- screenshots ---------------------------------------------------
    shot = await call("screenshot", {"browser_id": a})
    blob = next((c for c in shot.content if getattr(c, "type", None) == "image"), None)
    print("\nscreenshot A ->", f"{len(blob.data)} b64 chars" if blob else "none")

    # --- explicit teardown; never rely on "session end" ----------------
    for handle, label in ((a, "A"), (b, "B")):
        print(f"close {label} ->", (await call("close_browser", {"browser_id": handle})).structured_content)

    # --- a dead handle fails legibly -----------------------------------
    dead = await call("navigate", {"browser_id": a, "url": PAGE_A})
    print("\nreuse closed handle -> is_error:", dead.is_error)
    print(" ", dead.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
