"""plan: look at the screen once, write a numbered plan for the whole task."""

from __future__ import annotations

from typing import Any, Callable, Coroutine

from langchain.mcp import MCPAdapter
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from state import PlanExecuteState
from utils.hierarchical_logger import get_hierarchical_logger

from .common import look, parse_plan, screen_message

PLAN_PROMPT = """You are the PLANNER of a computer-use agent. Another agent will execute
your plan one step at a time on the desktop shown to you.

Write a numbered plan that accomplishes the user's task from the CURRENT screen.

RULES
- One concrete action per step: "Press Win+R", "Type notepad and press Enter",
  "Click the File menu", "Type the text 'Hello world'", "Press Ctrl+S", ...
- Look at the screen first: if the app is already open, do not open it again;
  if a dialog is in the way, deal with it first.
- Prefer keyboard shortcuts where they exist.
- End with a verification step ("Confirm the title bar shows aaa.txt").
- Output ONLY the numbered list, one step per line, nothing else.

DESKTOP NOTES FROM THE SERVER
{instructions}"""


def make_plan_node(
    mcp: MCPAdapter, planner: BaseChatModel, omniparser_url: str
) -> Callable[[PlanExecuteState], Coroutine[Any, Any, dict[str, Any]]]:
    system = SystemMessage(content=PLAN_PROMPT.format(instructions=mcp.client.instructions or "(none)"))

    async def plan(state: PlanExecuteState) -> dict[str, Any]:
        big_cycle = state.get("big_cycle_count", 0) + 1
        node_step = state.get("node_step_count", 0) + 1
        print("\n" + "=" * 70)
        print(f"📋 PLAN   (cycle {big_cycle}, node step {node_step})")
        print("=" * 70)

        h = get_hierarchical_logger()
        if h:
            h.start_node_step("plan", node_step, big_cycle)

        screen, screen_size = await look(mcp, omniparser_url, state.get("screen_size"), log_as="screen_analysis")

        messages = [system, HumanMessage(content=f"TASK: {state['task']}"), screen_message(screen)]
        response = await planner.ainvoke(messages)
        text = str(response.content).strip()
        if h:
            h.log_llm_interaction(messages, response, model_name="planner", metadata={"purpose": "plan"})

        steps = parse_plan(text)
        print(f"📝 plan ({len(steps)} steps):")
        for s in steps:
            print(f"   {s['step_number']}. {s['description']}")
        if not steps:
            print(f"   ⚠️  could not parse a plan from:\n{text[:400]}")

        return {
            "plan": steps,
            "screen": screen,
            "screen_size": screen_size,
            "big_cycle_count": big_cycle,
            "node_step_count": node_step,
        }

    return plan
