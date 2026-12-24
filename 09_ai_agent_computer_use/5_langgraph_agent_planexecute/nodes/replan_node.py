"""replan: look at the screen, decide COMPLETE or CONTINUE (with a fresh plan)."""

from __future__ import annotations

from typing import Any, Callable, Coroutine, Literal

from langchain.mcp import MCPAdapter
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END

from state import PlanExecuteState
from utils.hierarchical_logger import get_hierarchical_logger

from .common import look, parse_plan, plan_as_text, screen_message

REPLAN_PROMPT = """You are the REPLANNER of a computer-use agent. Judge from the CURRENT SCREEN
whether the user's task is completely done.

Answer in exactly this format:

DECISION: COMPLETE | CONTINUE
REASON: <one line, grounded in what you SEE on the screen>
PLAN:
1. <next step>
2. <following step>
...

- COMPLETE only if every part of the task is visibly achieved on screen.
- If CONTINUE, the PLAN is the REMAINING work from the current screen - do not
  repeat what is already done, and fix whatever went wrong.
- Same rules as the planner: one concrete action per step, shortcuts preferred,
  end with a verification step. Omit the PLAN section when COMPLETE.

DESKTOP NOTES FROM THE SERVER
{instructions}"""


def make_replan_node(
    mcp: MCPAdapter, planner: BaseChatModel, omniparser_url: str
) -> Callable[[PlanExecuteState], Coroutine[Any, Any, dict[str, Any]]]:
    system = SystemMessage(content=REPLAN_PROMPT.format(instructions=mcp.client.instructions or "(none)"))

    async def replan(state: PlanExecuteState) -> dict[str, Any]:
        node_step = state.get("node_step_count", 0) + 1
        big_cycle = state.get("big_cycle_count", 1)
        replan_count = state.get("replan_count", 0)
        print("\n" + "=" * 70)
        print(f"🔄 REPLAN   (cycle {big_cycle}, node step {node_step}, replans so far {replan_count}/{state.get('max_replans')})")
        print("=" * 70)

        h = get_hierarchical_logger()
        if h:
            h.start_node_step("replan", node_step, big_cycle)

        screen, screen_size = await look(mcp, omniparser_url, state.get("screen_size"), log_as="screen_analysis")

        messages = [
            system,
            HumanMessage(content=f"TASK: {state['task']}\n\nPLAN SO FAR (attempted steps are ticked):\n{plan_as_text(state['plan'])}"),
            screen_message(screen),
        ]
        response = await planner.ainvoke(messages)
        text = str(response.content).strip()
        if h:
            h.log_llm_interaction(messages, response, model_name="planner", metadata={"purpose": "replan", "replan_count": replan_count})

        decision = "CONTINUE"
        reason = ""
        for line in text.splitlines():
            if line.upper().startswith("DECISION:"):
                decision = "COMPLETE" if "COMPLETE" in line.upper() else "CONTINUE"
            elif line.upper().startswith("REASON:"):
                reason = line.split(":", 1)[1].strip()
        new_plan = parse_plan(text.split("PLAN:", 1)[1]) if "PLAN:" in text else []

        print(f"   decision: {decision} — {reason}")
        update: dict[str, Any] = {
            "screen": screen,
            "screen_size": screen_size,
            "node_step_count": node_step,
        }

        if decision == "COMPLETE":
            print("   🎉 task complete")
            update |= {"task_completed": True, "should_continue": False}
            return update

        # CONTINUE: still work left, or a plan step remains from before.
        remaining = [s for s in state["plan"] if s["status"] != "completed"]
        if replan_count >= state.get("max_replans", 3):
            print(f"   ⏰ replan limit reached ({state.get('max_replans')})")
            update |= {"task_completed": False, "should_continue": False}
            return update
        if new_plan:
            print(f"   📝 new plan ({len(new_plan)} steps):")
            for s in new_plan:
                print(f"      {s['step_number']}. {s['description']}")
            update |= {
                "plan": new_plan,
                "replan_count": replan_count + 1,
                "should_continue": True,
                "big_cycle_count": big_cycle + 1,
            }
        elif remaining:
            print(f"   ▶ continuing with the {len(remaining)} remaining step(s)")
            update |= {"should_continue": True}
        else:
            print("   ⚠️ no plan given and nothing left to do - stopping")
            update |= {"task_completed": False, "should_continue": False}
        return update

    return replan


def route_after_replan(state: PlanExecuteState) -> Literal["execute", "__end__"]:
    return "execute" if state.get("should_continue", True) else END
