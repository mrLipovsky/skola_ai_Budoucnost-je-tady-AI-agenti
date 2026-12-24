"""Computer-use MCP server — MCP 2026-07-28 ("v2"), official `MCPServer` API.

This is the Version_2 `pyautogui_mcp_server` rebuilt for the stateless protocol.
It runs INSIDE the machine you want an agent to drive (the Windows VM from
`../1_vm`) and publishes the keyboard, the mouse and the screen as MCP tools.

What changed since Version_2, and why (see ../../2_MCP/8_MIGRATION):

  * `mcp.server.lowlevel.Server` + `StreamableHTTPSessionManager` + ~110 lines
    of hand-written JSON schemas + a 50-branch `if name == ...` dispatcher
    ->  `MCPServer` + type hints. The schema IS the signature.
  * Tool results are Pydantic models, so every call carries `structuredContent`
    the agent can read as a dict, not a JSON string it has to parse.
  * `take_screenshot` returns a real MCP `Image` content block instead of
    base64 hidden inside a JSON string. Inspector and Claude Desktop render it.
  * There is NO session. Every request stands alone (`_meta` carries the
    protocol version, `server/discover` replaces `initialize`). The screen is
    the state, and it lives on this machine — no handle is needed, because
    there is exactly one desktop behind this server.
  * `tools/list` is served with a `ttlMs` cache hint (the catalogue is static)
    and `server/discover` carries `instructions` with the platform's keyboard
    conventions, so the agent code stays OS-agnostic.
  * `mouse_position` is new. The Version_2 Plan-Execute agent called it and it
    did not exist. `keyboard_press` now TAPS a key; holding is `keyboard_hold`.
  * `--dry-run` logs actions instead of performing them.

Run (inside the VM, or on any machine you are willing to hand over):

    uv sync
    uv run python server.py                       # http://0.0.0.0:8000/mcp
    uv run python server.py --dry-run             # look, don't touch
    uv run python server.py --config config.json  # failsafe / pause / rate limit

Smoke test from another terminal:  uv run python client.py
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from typing import Literal

from mcp.server import CacheHint, MCPServer
from mcp.server.mcpserver import Image
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from desktop import Desktop, platform_hints

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", stream=sys.stderr)
logger = logging.getLogger("computer-use")

# One desktop per process. Configured in main() before the server starts;
# module-level so the tool functions can reach it.
desktop = Desktop()

server = MCPServer(
    "computer-use",
    version="0.2.0",
    # `instructions` travel in server/discover — the client sees them before its
    # first tool call. This is where the OS-specific advice belongs: the SERVER
    # knows what desktop it is standing on; the agent should not have to.
    instructions=(
        "Remote control of one desktop: keyboard, mouse and screen. Coordinates are "
        "screen pixels with (0, 0) top-left; get_screen_size tells you the bounds. "
        "The screen is the state — after every action, take a screenshot (or let "
        "your harness do it) and verify the effect before assuming success. "
        + platform_hints()
    ),
    cache_hints={
        # The tool catalogue never changes while the process lives; let clients
        # (and their LLM prompt caches) skip tools/list for five minutes.
        "tools/list": CacheHint(ttl_ms=300_000, scope="public"),
        # desktop://info includes the mouse-independent screen size — stable —
        # but also held keys, so keep it short and per-client.
        "resources/read": CacheHint(ttl_ms=5_000, scope="private"),
        "server/discover": CacheHint(ttl_ms=3_600_000, scope="public"),
    },
)

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True)
# Typing and clicking change the world outside the model's view; say so.
ACTS_ON_DESKTOP = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True)


# ------------------------------------------------------------------ results
# NOTE: a bare `-> dict` produces NO outputSchema and `structured_content`
# comes back None. Declare models. (Lesson 6.1 learned this the hard way.)
class ScreenSize(BaseModel):
    width: int
    height: int


class Point(BaseModel):
    x: int
    y: int


class Done(BaseModel):
    """Every mutating tool returns this. If it failed, the call is `isError`
    with the reason as text — there is no `ok: false` variant on purpose."""

    action: str
    detail: str


class Located(BaseModel):
    found: bool
    left: int | None = None
    top: int | None = None
    width: int | None = None
    height: int | None = None
    center: Point | None = None


# ------------------------------------------------------------------ screen
@server.tool(annotations=READ_ONLY)
def get_screen_size() -> ScreenSize:
    """Screen resolution in pixels. Every x/y you send must be inside it."""
    w, h = desktop.screen_size()
    return ScreenSize(width=w, height=h)


@server.tool(annotations=READ_ONLY)
def mouse_position() -> Point:
    """Where the mouse cursor is right now."""
    x, y = desktop.mouse_position()
    return Point(x=x, y=y)


@server.tool(annotations=READ_ONLY)
def take_screenshot(
    region: list[int] | None = Field(
        default=None,
        description="Optional [x, y, width, height] to capture only part of the screen.",
    ),
    scale_to_screen: bool = Field(
        default=True,
        description="Resize the image to the mouse coordinate space, so a pixel in the image IS a "
        "screen coordinate (matters on HiDPI/Retina displays). False returns the raw capture.",
    ),
) -> Image:
    """Capture the screen (or a region) as a PNG image whose pixels map 1:1 to mouse coordinates."""
    return Image(data=desktop.screenshot(region, scale_to_screen=scale_to_screen), format="png")


@server.tool(annotations=READ_ONLY)
def locate_image(
    template_path: str = Field(description="Path to a template PNG on the SERVER machine."),
    confidence: float = Field(default=0.9, ge=0.0, le=1.0),
) -> Located:
    """Find a template image on screen (OpenCV template matching, if installed)."""
    box = desktop.locate_image(template_path, confidence)
    if box is None:
        return Located(found=False)
    return Located(
        found=True,
        **box,
        center=Point(x=box["left"] + box["width"] // 2, y=box["top"] + box["height"] // 2),
    )


# ------------------------------------------------------------------ keyboard
@server.tool(annotations=ACTS_ON_DESKTOP)
def keyboard_hotkey(
    keys: list[str] = Field(description="Keys pressed together, e.g. ['ctrl', 'c'] or ['win', 'r']."),
) -> Done:
    """Press a key combination (shortcut) and release it."""
    desktop.hotkey(keys)
    return Done(action="keyboard_hotkey", detail="+".join(keys))


@server.tool(annotations=ACTS_ON_DESKTOP)
def keyboard_type(
    text: str = Field(description="Text to type. ASCII only; use keyboard_hotkey for special keys."),
    interval: float = Field(default=0.0, ge=0.0, description="Seconds between keystrokes."),
) -> Done:
    """Type text into whatever currently has keyboard focus."""
    desktop.type_text(text, interval)
    return Done(action="keyboard_type", detail=f"typed {len(text)} characters")


@server.tool(annotations=ACTS_ON_DESKTOP)
def keyboard_press(
    key: str = Field(description="Key name, e.g. 'enter', 'esc', 'tab', 'down', 'f5', 'a'."),
    presses: int = Field(default=1, ge=1, description="How many times to tap it."),
) -> Done:
    """Tap a single key: press and release. Use this for Enter, Escape, Tab, arrows."""
    # Version_2 named the press-and-HOLD tool `keyboard_press`, and a local
    # model duly called keyboard_press('enter') meaning "tap Enter" — leaving
    # Enter held down. Names are part of the API the model reads: the plain
    # word now does the plain thing, and holding is spelled out.
    desktop.press(key, presses)
    return Done(action="keyboard_press", detail=f"tapped {key} x{presses}")


@server.tool(annotations=ACTS_ON_DESKTOP)
def keyboard_hold(key: str = Field(description="Key name, e.g. 'shift', 'ctrl', 'alt'.")) -> Done:
    """Press and HOLD a key until keyboard_release. Held keys are listed in desktop://info."""
    desktop.key_down(key)
    return Done(action="keyboard_hold", detail=f"holding {key}")


@server.tool(annotations=ACTS_ON_DESKTOP)
def keyboard_release(key: str = Field(description="Key name previously passed to keyboard_hold.")) -> Done:
    """Release a key held by keyboard_hold."""
    desktop.key_up(key)
    return Done(action="keyboard_release", detail=f"released {key}")


# ------------------------------------------------------------------ mouse
@server.tool(annotations=ACTS_ON_DESKTOP)
def mouse_click(
    x: int,
    y: int,
    clicks: int = Field(default=1, ge=1, description="1 = single, 2 = double, ..."),
    button: Literal["left", "right", "middle"] = "left",
) -> Done:
    """Click at screen coordinates (x, y)."""
    desktop.click(x, y, clicks, button)
    return Done(action="mouse_click", detail=f"{button} x{clicks} at ({x}, {y})")


@server.tool(annotations=ACTS_ON_DESKTOP)
def mouse_double_click(x: int, y: int) -> Done:
    """Double-click at (x, y) — open a file, select a word."""
    desktop.double_click(x, y)
    return Done(action="mouse_double_click", detail=f"at ({x}, {y})")


@server.tool(annotations=ACTS_ON_DESKTOP)
def mouse_right_click(x: int, y: int) -> Done:
    """Right-click at (x, y) — usually opens a context menu."""
    desktop.right_click(x, y)
    return Done(action="mouse_right_click", detail=f"at ({x}, {y})")


@server.tool(annotations=ACTS_ON_DESKTOP)
def mouse_move(
    x: int,
    y: int,
    duration: float = Field(default=0.0, ge=0.0, description="Seconds to animate the move; 0 = jump."),
) -> Done:
    """Move the cursor to (x, y) without clicking — e.g. to reveal a hover menu."""
    desktop.move(x, y, duration)
    return Done(action="mouse_move", detail=f"to ({x}, {y})")


@server.tool(annotations=ACTS_ON_DESKTOP)
def mouse_scroll(
    x: int,
    y: int,
    clicks: int = Field(description="Wheel clicks: positive scrolls UP, negative scrolls DOWN."),
) -> Done:
    """Scroll the mouse wheel with the cursor at (x, y)."""
    desktop.scroll(x, y, clicks)
    return Done(action="mouse_scroll", detail=f"{clicks:+d} at ({x}, {y})")


@server.tool(annotations=ACTS_ON_DESKTOP)
def mouse_drag(
    from_x: int,
    from_y: int,
    to_x: int,
    to_y: int,
    duration: float = Field(default=0.5, ge=0.0, description="Seconds for the drag; 0 is often too fast for apps to notice."),
) -> Done:
    """Press the left button at (from_x, from_y), move to (to_x, to_y), release."""
    desktop.drag(from_x, from_y, to_x, to_y, duration)
    return Done(action="mouse_drag", detail=f"({from_x}, {from_y}) -> ({to_x}, {to_y})")


# ------------------------------------------------------------------ resource
@server.resource("desktop://info", mime_type="application/json")
def desktop_info() -> str:
    """Platform, screen size, safety settings and currently held keys."""
    return json.dumps(desktop.info(), indent=2)


# ------------------------------------------------------------------ main
def main() -> None:
    global desktop

    parser = argparse.ArgumentParser(description="Computer-use MCP server (2026-07-28)")
    parser.add_argument("--host", default="0.0.0.0", help="bind address (0.0.0.0 so the host can reach a VM)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--transport", choices=["streamable-http", "stdio"], default="streamable-http")
    parser.add_argument("--config", help="JSON file: failsafe, pause, rate_limit (see config.example.json)")
    parser.add_argument("--dry-run", action="store_true", help="log actions instead of performing them")
    args = parser.parse_args()

    config: dict = {}
    if args.config:
        if not os.path.exists(args.config):
            parser.error(f"config file not found: {args.config}")
        with open(args.config, encoding="utf-8") as f:
            config = json.load(f)

    desktop = Desktop(config, dry_run=args.dry_run)
    w, h = desktop.screen_size()
    logger.info("desktop %sx%s, dry_run=%s, failsafe=%s", w, h, args.dry_run, config.get("failsafe", True))

    if args.transport == "stdio":
        server.run(transport="stdio")
    else:
        logger.info("MCP endpoint: http://%s:%s/mcp", args.host, args.port)
        server.run(transport="streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
