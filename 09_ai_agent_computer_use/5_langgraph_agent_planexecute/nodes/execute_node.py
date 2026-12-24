"""execute: a small ReAct loop that carries out ONE plan step.

    execute_agent ──tool call──▶ execute_tools ──▶ execute_agent ... ──no tool call──▶ END

Built as a LangGraph subgraph over the same state, compiled once, and invoked
by the outer `execute` node with a fresh `messages` list per plan step.
"""

from __future__ import annotations

from typing import Any, Callable, Coroutine, Literal

from langchain.mcp import MCPAdapter
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, StateGraph

from state import PlanExecuteState
from utils.hierarchical_logger import get_hierarchical_logger

from .common import look, plan_as_text, screen_message
from .tool_node import ToolNode

EXECUTE_PROMPT = """You are the OPERATOR of a computer-use agent. A planner has written the plan
below; you carry out ONE step of it, on the desktop shown to you.

YOUR STEP: {step}

THE WHOLE PLAN (for context only - do NOT do the other steps):
{plan}

HOW TO WORK
- The screen is captured and analysed before every turn: an image with numbered
  boxes and a list of elements with CENTRE coordinates in screen pixels. Use
  those coordinates with the mouse tools.
- One tool call per turn. Then look at the new screen and VERIFY it worked.
- When your step is visibly done, reply "DONE: <one line>" with NO tool call.
- If it cannot be done from this screen, reply "FAILED: <why>" with NO tool call.
  The planner will adjust the plan.

DESKTOP NOTES FROM THE SERVER
{instructions}"""


def _current_step_index(state: PlanExecuteState) -> int | None:
    for i, s in enumerate(state.get("plan", [])):
        if s["status"] != "completed":
            return i
    return None


def make_execute_subgraph(
    mcp: MCPAdapter, operator_with_tools: BaseChatModel, tools: list[BaseTool], omniparser_url: str
):
    async def execute_agent(state: PlanExecuteState) -> dict[str, Any]:
        idx = _current_step_index(state)
        if idx is None:
            return {"messages": []}
        step = state["plan"][idx]
        small_cycle = state.get("execution_iterations", 0) + 1
        print(f"\n   ── step {step['step_number']}/{len(state['plan'])} · attempt {small_cycle}/{state.get('max_execution_iterations')}: {step['description']}")

        h = get_hierarchical_logger()
        if h:
            h.start_small_cycle(small_cycle)

        screen, screen_size = await look(mcp, omniparser_url, state.get("screen_size"), log_as="screen_analysis")

        system = SystemMessage(
            content=EXECUTE_PROMPT.format(
                step=step["description"],
                plan=plan_as_text(state["plan"]),
                instructions=mcp.client.instructions or "(none)",
            )
        )
        # This step's own history (AI turns + tool results) plus the CURRENT
        # screen as the last message of this request only.
        messages = [system, *state["messages"], screen_message(screen)]
        response = await operator_with_tools.ainvoke(messages)

        if response.tool_calls:
            for tc in response.tool_calls:
                print(f"   🔧 {tc['name']}({tc['args']})")
        else:
            print(f"   💬 {str(response.content)[:300]}")
        if h:
            h.log_llm_interaction(
                messages, response, model_name="agent",
                metadata={"purpose": "execute", "step": step["description"], "small_cycle": small_cycle},
            )

        return {
            "messages": [response],
            "execution_iterations": small_cycle,
            "screen": screen,
            "screen_size": screen_size,
        }

    def route(state: PlanExecuteState) -> Literal["execute_tools", "__end__"]:
        last = state["messages"][-1] if state["messages"] else None
        if not (isinstance(last, AIMessage) and last.tool_calls):
            return END  # DONE / FAILED - the operator stopped calling tools
        if state.get("execution_iterations", 0) >= state.get("max_execution_iterations", 10):
            print("   ⏰ max attempts for this step - handing back to the replanner")
            return END
        return "execute_tools"

    g = StateGraph(PlanExecuteState)
    g.add_node("execute_agent", execute_agent)
    g.add_node("execute_tools", ToolNode(tools))
    g.set_entry_point("execute_agent")
    g.add_conditional_edges("execute_agent", route, {"execute_tools": "execute_tools", END: END})
    g.add_edge("execute_tools", "execute_agent")
    return g.compile()


def make_execute_node(subgraph) -> Callable[[PlanExecuteState], Coroutine[Any, Any, dict[str, Any]]]:
    async def execute(state: PlanExecuteState) -> dict[str, Any]:
        node_step = state.get("node_step_count", 0) + 1
        big_cycle = state.get("big_cycle_count", 1)
        print("\n" + "=" * 70)
        print(f"🚀 EXECUTE   (cycle {big_cycle}, node step {node_step})")
        print("=" * 70)

        idx = _current_step_index(state)
        if idx is None or not state.get("should_continue", True):
            print("   nothing to execute")
            return {"node_step_count": node_step}

        h = get_hierarchical_logger()
        if h:
            h.start_node_step("execute", node_step, big_cycle)

        # Fresh ReAct history for this step; the outer `messages` keeps a copy
        # of everything for the record (add_messages appends).
        result = await subgraph.ainvoke(
            {**state, "messages": [], "execution_iterations": 0},
            config={"recursion_limit": 2 * state.get("max_execution_iterations", 10) + 5},
        )

        plan = [dict(s) for s in state["plan"]]
        plan[idx]["status"] = "completed"  # attempted; the replanner judges the screen
        done = sum(1 for s in plan if s["status"] == "completed")
        print(f"\n   ✔ step {plan[idx]['step_number']} attempted in {result.get('execution_iterations', 0)} turn(s) · {done}/{len(plan)} steps")

        return {
            "messages": result.get("messages", []),
            "plan": plan,
            "screen": result.get("screen"),
            "screen_size": result.get("screen_size"),
            "node_step_count": node_step,
        }

    return execute
