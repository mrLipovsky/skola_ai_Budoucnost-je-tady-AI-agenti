"""See the screen: screenshot over MCP, UI elements from OmniParser.

This is NOT a tool the model calls. It runs automatically before every agent
turn, so the model always reasons about the CURRENT screen and never has to
remember to look.

Two things the Version_2 code got subtly wrong are fixed here:

  * Coordinates. OmniParser returns boxes normalised to the image; the mouse
    tools want SCREEN pixels. Those differ on HiDPI displays. The server now
    scales screenshots to the mouse coordinate space, and we still take the
    screen size from `get_screen_size` rather than from the image - so the
    element list is right even if someone passes scale_to_screen=False.
  * No OmniParser, no picture. Version_2 sent the model NOTHING when the parser
    was down. Now the raw screenshot goes to the model instead, so it can still
    act - just without the element list.

The three MCP calls the harness makes itself (screenshot, screen size, cursor)
go through the FastMCP client under the MCPAdapter (`mcp.client`), not through
a LangChain tool - the model never sees them.
"""

from __future__ import annotations

import base64
import io
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx
from fastmcp import Client
from PIL import Image, ImageDraw

logger = logging.getLogger("computer-use.screen")

# The image handed to the model. 800 px wide is enough to read the numbered
# boxes OmniParser draws, and cuts the per-step token cost a lot.
MODEL_IMAGE_MAX_WIDTH = 800


@dataclass
class ScreenState:
    screenshot_b64: str  # full-resolution PNG, screen coordinates
    width: int  # SCREEN width (mouse space)
    height: int
    elements: list[dict[str, Any]] = field(default_factory=list)  # OmniParser output, ids added
    model_image_b64: str | None = None  # what the model is shown (annotated if we have it)
    cursor: tuple[int, int] | None = None
    error: str | None = None

    @property
    def has_elements(self) -> bool:
        return bool(self.elements)


# ------------------------------------------------------------- harness calls
# Each one calls the MCP tool of the same name and reads the typed result:
# the image block of the screenshot, `structured_content` of the others.


async def take_screenshot(client: Client) -> bytes:
    """PNG bytes. The server scales HiDPI captures so pixels == mouse coords."""
    result = await client.call_tool("take_screenshot", {})  # a server error raises ToolError
    block = next((b for b in result.content if b.type == "image"), None)
    if block is None:
        raise RuntimeError("take_screenshot returned no image block")
    return base64.b64decode(block.data)


async def get_screen_size(client: Client) -> tuple[int, int]:
    result = await client.call_tool("get_screen_size", {})
    return int(result.structured_content["width"]), int(result.structured_content["height"])


async def mouse_position(client: Client) -> tuple[int, int] | None:
    result = await client.call_tool("mouse_position", {}, raise_on_error=False)
    if result.is_error:
        return None
    return int(result.structured_content["x"]), int(result.structured_content["y"])


async def analyze_screen(
    client: Client,
    *,
    omniparser_url: str,
    screen_size: tuple[int, int],
    with_cursor: bool = False,
) -> ScreenState:
    """Screenshot -> OmniParser -> ScreenState. Never raises: a broken parser
    degrades to 'raw screenshot, no elements' and says so in `error`."""
    width, height = screen_size

    png = await take_screenshot(client)
    screenshot_b64 = base64.b64encode(png).decode()
    state = ScreenState(screenshot_b64=screenshot_b64, width=width, height=height)

    if with_cursor:
        state.cursor = await mouse_position(client)

    try:
        async with httpx.AsyncClient(timeout=180.0) as http:
            resp = await http.post(omniparser_url, json={"base64_image": screenshot_b64})
        if resp.status_code != 200:
            raise RuntimeError(f"OmniParser HTTP {resp.status_code}: {resp.text[:200]}")
        payload = resp.json()
        elements = payload.get("parsed_content_list", []) or []
        for idx, el in enumerate(elements):
            el["id"] = idx  # OmniParser numbers its boxes from 0; keep the ids aligned
        state.elements = elements
        annotated = payload.get("som_image_base64")
    except Exception as exc:  # noqa: BLE001 - degrade, do not die
        state.error = f"OmniParser unavailable ({exc}); using the raw screenshot"
        logger.warning(state.error)
        annotated = None

    # What the model sees: the annotated image if we have one, else the raw one.
    state.model_image_b64 = _model_image(annotated or screenshot_b64, state.cursor, (width, height))
    return state


def _model_image(png_b64: str, cursor: tuple[int, int] | None, screen: tuple[int, int]) -> str:
    """Draw the cursor (if known) and shrink to MODEL_IMAGE_MAX_WIDTH."""
    img = Image.open(io.BytesIO(base64.b64decode(png_b64))).convert("RGB")
    if cursor is not None:
        # The annotated image is the screenshot's size, which is the screen's
        # size after the server's scale_to_screen - so cursor coords map 1:1.
        sx, sy = img.width / screen[0], img.height / screen[1]
        cx, cy = int(cursor[0] * sx), int(cursor[1] * sy)
        d = ImageDraw.Draw(img)
        d.line([(cx - 20, cy), (cx + 20, cy)], fill=(255, 0, 0), width=3)
        d.line([(cx, cy - 20), (cx, cy + 20)], fill=(255, 0, 0), width=3)
        d.ellipse([(cx - 10, cy - 10), (cx + 10, cy + 10)], outline=(255, 0, 0), width=3)
    if img.width > MODEL_IMAGE_MAX_WIDTH:
        ratio = MODEL_IMAGE_MAX_WIDTH / img.width
        img = img.resize((MODEL_IMAGE_MAX_WIDTH, int(img.height * ratio)), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def format_elements_for_prompt(state: ScreenState, max_elements: int = 200) -> str:
    """The element list the model reads. Coordinates are SCREEN pixels."""
    lines = [f"Screen size: {state.width}x{state.height} (mouse coordinates)."]
    if state.cursor:
        lines.append(f"Mouse cursor at: ({state.cursor[0]}, {state.cursor[1]}) - drawn as a red crosshair.")
    if state.error:
        lines.append(f"Note: {state.error}. Read positions from the screenshot directly.")
    if not state.elements:
        lines.append("No UI element list available.")
        return "\n".join(lines)

    types: dict[str, int] = {}
    for el in state.elements:
        t = el.get("type", "unknown")
        types[t] = types.get(t, 0) + 1
    lines.append(f"{len(state.elements)} UI elements detected (" + ", ".join(f"{k}: {v}" for k, v in sorted(types.items())) + ").")
    lines.append("Each line: [ID] type - text @ (x, y)   <- x, y is the element's CENTRE, ready for mouse_click.")

    for el in state.elements[:max_elements]:
        text = el.get("content") or el.get("text") or ""
        text = text[:60] + ("…" if len(text) > 60 else "")
        bbox = el.get("bbox") or []
        pos = ""
        if len(bbox) >= 4:
            cx = int((bbox[0] + bbox[2]) / 2 * state.width)
            cy = int((bbox[1] + bbox[3]) / 2 * state.height)
            pos = f" @ ({cx}, {cy})"
        lines.append(f"  [{el.get('id')}] {el.get('type', 'unknown')} - '{text}'{pos}")
    if len(state.elements) > max_elements:
        lines.append(f"  ... and {len(state.elements) - max_elements} more")
    return "\n".join(lines)
