"""analyze: look at the screen before every agent turn."""

from __future__ import annotations

from typing import Any, Callable, Coroutine

from langchain.mcp import MCPAdapter

from state import AgentState
from utils.screen_analyzer import analyze_screen, get_screen_size
from utils.step_logger import log_screen_analysis


def make_analyze_node(
    mcp: MCPAdapter, omniparser_url: str
) -> Callable[[AgentState], Coroutine[Any, Any, dict[str, Any]]]:
    async def analyze(state: AgentState) -> dict[str, Any]:
        print("\n📸 analyze: screenshot + OmniParser")
        screen_size = state.get("screen_size") or await get_screen_size(mcp.client)
        screen = await analyze_screen(mcp.client, omniparser_url=omniparser_url, screen_size=screen_size)

        log_screen_analysis(
            screen.screenshot_b64, screen.elements, len(screen.elements), screen.model_image_b64
        )
        if screen.error:
            print(f"   ⚠️  {screen.error}")
        print(f"   {len(screen.elements)} UI elements · screen {screen.width}x{screen.height}")
        return {"screen": screen, "screen_size": screen_size}

    return analyze
