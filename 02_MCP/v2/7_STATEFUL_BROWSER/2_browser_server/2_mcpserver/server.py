"""7.2 A browser MCP server built on server-minted handles.

THE PROBLEM
    A browser is expensive to start and must survive many tool calls. Under the
    old protocol you tied it to "the session" — and nobody could tell whether
    that meant the whole chat or a single call.

THE 2026-07-28 ANSWER  (SEP-2567)
    Mint an opaque handle from a tool. The model passes it back as an ordinary
    argument. The PROTOCOL is stateless; the BROWSER is not.

        launch_browser()                  -> {"browser_id": "brw_..."}
        navigate(browser_id, url)         -> {"title": ...}
        click(browser_id, selector)
        screenshot(browser_id)            -> image
        close_browser(browser_id)

Handle discipline, straight from the SEP:
  * opaque + >=128 bits of entropy      (brw_a1b2c3, never brw_user42)
  * validate on EVERY call
  * bounded lifetime, documented in the tool description
  * expire legibly so the model can recover on its own
  * explicit destroy tool; never rely on "session end" for cleanup

Run:  uv run python server.py        # http://127.0.0.1:8020/mcp
"""

import asyncio
import secrets
import time

from mcp.server import MCPServer
from mcp.server.mcpserver import Image
from playwright.async_api import Browser, Page, async_playwright
from pydantic import BaseModel

server = MCPServer(
    "browser-handles",
    instructions=(
        "Drive a real browser. Call launch_browser first and pass the returned "
        "browser_id to every other tool. Browsers expire after 15 minutes idle."
    ),
)

IDLE_TTL_SECONDS = 900


class BrowserHandle(BaseModel):
    browser_id: str


class PageState(BaseModel):
    browser_id: str
    url: str
    title: str


class Ok(BaseModel):
    ok: bool


# ---------------------------------------------------------------- registry
# One process-wide registry keyed by handle. In production this would be a
# shared pool (see 7.4) so any replica can serve any request.
class Session:
    def __init__(self, browser: Browser, page: Page) -> None:
        self.browser = browser
        self.page = page
        self.touched = time.time()


SESSIONS: dict[str, Session] = {}
_playwright = None
_lock = asyncio.Lock()


async def _ensure_playwright():
    global _playwright
    async with _lock:
        if _playwright is None:
            _playwright = await async_playwright().start()
    return _playwright


async def _sweep() -> None:
    """TTL-based GC. Session teardown is NOT a reliable cleanup signal."""
    now = time.time()
    for handle, session in list(SESSIONS.items()):
        if now - session.touched > IDLE_TTL_SECONDS:
            del SESSIONS[handle]
            try:
                await session.browser.close()
            except Exception:
                pass


async def _get(browser_id: str) -> Session:
    """Validate the handle on every single call."""
    await _sweep()
    session = SESSIONS.get(browser_id)
    if session is None:
        # Legible failure -> the model can just launch a new browser.
        raise ValueError(
            f"browser {browser_id} has expired or does not exist; "
            "call launch_browser again"
        )
    session.touched = time.time()
    return session


# ---------------------------------------------------------------- tools
@server.tool()
async def launch_browser() -> BrowserHandle:
    """Start a browser and return its handle. Browsers expire after 15 minutes idle."""
    pw = await _ensure_playwright()
    browser = await pw.chromium.launch(headless=True)
    page = await browser.new_page()

    # Opaque, 128+ bits of CSPRNG entropy.
    browser_id = "brw_" + secrets.token_urlsafe(16)
    SESSIONS[browser_id] = Session(browser, page)
    return BrowserHandle(browser_id=browser_id)


@server.tool()
async def navigate(browser_id: str, url: str) -> PageState:
    """Navigate an existing browser to a URL."""
    session = await _get(browser_id)
    await session.page.goto(url, wait_until="domcontentloaded")
    return PageState(
        browser_id=browser_id, url=session.page.url, title=await session.page.title()
    )


@server.tool()
async def click(browser_id: str, selector: str) -> PageState:
    """Click the first element matching a CSS selector."""
    session = await _get(browser_id)
    await session.page.click(selector)
    return PageState(
        browser_id=browser_id, url=session.page.url, title=await session.page.title()
    )


@server.tool()
async def screenshot(browser_id: str) -> Image:
    """Take a PNG screenshot of the current page."""
    session = await _get(browser_id)
    data = await session.page.screenshot(type="png")
    return Image(data=data, format="png")


@server.tool()
async def close_browser(browser_id: str) -> Ok:
    """Close a browser and release its handle."""
    session = await _get(browser_id)
    del SESSIONS[browser_id]
    await session.browser.close()
    return Ok(ok=True)


if __name__ == "__main__":
    server.run(transport="streamable-http", host="127.0.0.1", port=8020)
