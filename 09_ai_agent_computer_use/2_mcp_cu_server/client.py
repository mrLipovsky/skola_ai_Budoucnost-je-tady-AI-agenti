"""Smoke test for the computer-use server — read-only unless you say otherwise.

Every call below opens its OWN `Client`. Under 2026-07-28 there is no
initialize handshake and no session id, so that is cheap — and it proves the
point of the protocol: nothing but the request itself identifies the caller.

Two details worth noticing, both measured with the SDK's debug log:

  * `mode="2026-07-28"` + `prior_discover=` skips the `server/discover` probe.
    A default `Client(url)` probes on every connect; pinning adopts the version
    handed to it and goes straight to the tool call.
  * The first `call_tool` on a fresh Client also sends `tools/list` — the SDK
    validates `structuredContent` against the tool's outputSchema. Because the
    server marks `tools/list` with `ttlMs=300000, cacheScope=public` (chapter
    6.5), a `CacheConfig(store=...)` SHARED between Clients turns that into a
    cache hit. Net: one tool call = one HTTP POST. That is the ttlMs hint doing
    real work, not decoration.

    uv run python client.py                        # discover, list, screenshot
    uv run python client.py --url http://VM:8000/mcp
    uv run python client.py --act                  # ALSO move the mouse (safe, visible)

The screenshot is written to screenshot.png next to this file.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json

from mcp.client import Client
from mcp.client.caching import CacheConfig, InMemoryResponseCacheStore
from PIL import Image

PROTOCOL = "2026-07-28"


async def main(url: str, act: bool) -> None:
    # --- 1. discover: the replacement for initialize -----------------------
    async with Client(url) as c:  # mode="auto": probes server/discover
        discovered = await c.session.discover()
        print(f"server:      {c.server_info.name if c.server_info else '?'} {c.server_info.version if c.server_info else ''}")
        print(f"protocol:    {c.protocol_version}")
        print(f"instructions:\n  {c.instructions}\n")

    # One response cache shared by every Client below. `partition` is the
    # caller's identity for private-scoped entries; anything non-empty is fine
    # for a single-user smoke test.
    cache_store = InMemoryResponseCacheStore()

    def connect() -> Client:
        return Client(
            url,
            mode=PROTOCOL,  # adopt directly — no discover probe
            prior_discover=discovered,
            cache=CacheConfig(store=cache_store, partition="smoke-test"),
        )

    # --- 2. the catalogue, with its cache hint -----------------------------
    async with connect() as c:
        listed = await c.list_tools()  # goes to the wire ONCE; the store keeps it 300 s
        print(f"tools/list   ttl_ms={listed.ttl_ms} scope={listed.cache_scope}")
        for t in listed.tools:
            ro = t.annotations.read_only_hint if t.annotations else None
            print(f"  [{'r' if ro else 'W'}] {t.name:20} {t.description}")
        print()

    # --- 3. a resource -------------------------------------------------------
    async with connect() as c:
        info = await c.read_resource("desktop://info")
        print("desktop://info ->", json.dumps(json.loads(info.contents[0].text)))

    # --- 4. read-only tools, one Client each, one POST each -----------------
    async with connect() as c:
        await c.list_tools()  # cache hit: no request; seeds the output-schema validator
        size = (await c.call_tool("get_screen_size", {})).structured_content
        print("get_screen_size ->", size)
    async with connect() as c:
        await c.list_tools()
        pos = (await c.call_tool("mouse_position", {})).structured_content
        print("mouse_position  ->", pos)

    # --- 5. the screenshot arrives as an MCP image block --------------------
    async with connect() as c:
        await c.list_tools()
        shot = await c.call_tool("take_screenshot", {})
        block = next(b for b in shot.content if b.type == "image")
        png = base64.b64decode(block.data)
        img = Image.open(io.BytesIO(png))
        img.save("screenshot.png")
        print(f"take_screenshot -> {block.mime_type} {img.width}x{img.height}, {len(png):,} bytes -> screenshot.png")

    # --- 6. an off-screen click fails LEGIBLY, without touching anything ----
    async with connect() as c:
        await c.list_tools()
        bad = await c.call_tool("mouse_click", {"x": size["width"] + 500, "y": 10})
        print("off-screen click -> is_error:", bad.is_error, "|", bad.content[0].text)

    # --- 7. optionally, prove the desktop moves ------------------------------
    if act:
        async with connect() as c:
            await c.list_tools()
            x, y = size["width"] // 2, size["height"] // 2
            r = await c.call_tool("mouse_move", {"x": x, "y": y, "duration": 1.0})
            print("mouse_move ->", r.structured_content)
        async with connect() as c:
            await c.list_tools()
            print("mouse_position ->", (await c.call_tool("mouse_position", {})).structured_content)
    else:
        print("\n(read-only run; add --act to move the mouse to the screen centre)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    ap.add_argument("--act", action="store_true", help="also move the mouse")
    a = ap.parse_args()
    asyncio.run(main(a.url, a.act))
