"""Bits shared by the plan / execute / replan nodes."""

from __future__ import annotations

import re
from typing import Any

from langchain.mcp import MCPAdapter
from langchain_core.messages import HumanMessage

from state import PlanStep
from utils.screen_analyzer import ScreenState, analyze_screen, format_elements_for_prompt, get_screen_size
from utils.hierarchical_logger import get_hierarchical_logger


async def look(mcp: MCPAdapter, omniparser_url: str, screen_size: tuple[int, int] | None, *, log_as: str) -> tuple[ScreenState, tuple[int, int]]:
    """Screenshot + OmniParser + cursor, logged. Returns (screen, screen_size)."""
    screen_size = screen_size or await get_screen_size(mcp.client)
    screen = await analyze_screen(mcp.client, omniparser_url=omniparser_url, screen_size=screen_size, with_cursor=True)
    if screen.error:
        print(f"   ⚠️  {screen.error}")
    print(f"   👀 {len(screen.elements)} UI elements · cursor {screen.cursor} · screen {screen.width}x{screen.height}")
    h = get_hierarchical_logger()
    if h:
        h.log_action(
            action_type=log_as,
            data={"element_count": len(screen.elements), "cursor": screen.cursor, "error": screen.error},
            screenshot=screen.screenshot_b64,
            annotated_screenshot=screen.model_image_b64,
            parsed_elements=screen.elements,
        )
    return screen, screen_size


def screen_message(screen: ScreenState | None) -> HumanMessage:
    """The screen as ONE multimodal message: element list + (annotated) image."""
    if screen is None:
        return HumanMessage(content="CURRENT SCREEN: unavailable.")
    content: list[dict[str, Any]] = [{"type": "text", "text": "CURRENT SCREEN:\n" + format_elements_for_prompt(screen)}]
    if screen.model_image_b64:
        content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screen.model_image_b64}"}})
    return HumanMessage(content=content)


_NUMBERED = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+(.*\S)\s*$")


def parse_plan(text: str) -> list[PlanStep]:
    """'1. Do X\\n2. Do Y' -> [PlanStep, PlanStep]. Ignores everything else."""
    steps: list[PlanStep] = []
    for line in text.splitlines():
        m = _NUMBERED.match(line)
        if m:
            steps.append(PlanStep(step_number=len(steps) + 1, description=m.group(1), status="pending"))
    return steps


def plan_as_text(plan: list[PlanStep]) -> str:
    if not plan:
        return "(no plan)"
    return "\n".join(
        f"{'✅' if s['status'] == 'completed' else '⏳'} {s['step_number']}. {s['description']}" for s in plan
    )
