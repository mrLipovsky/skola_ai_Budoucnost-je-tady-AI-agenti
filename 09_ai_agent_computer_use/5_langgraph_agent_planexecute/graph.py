"""Plan-Execute: plan once, execute one step at a time, replan from the screen.

    ┌──────┐    ┌─────────┐    ┌────────┐  CONTINUE
    │ plan │───▶│ execute │───▶│ replan │──────────┐
    └──────┘    └─────────┘    └────────┘          │
                     ▲             │ COMPLETE      │
                     │             ▼               │
                     │           [END]             │
                     └─────────────────────────────┘

`execute` is itself a ReAct subgraph (nodes/execute_node.py) that runs ONE
plan step - the same observe/act/verify loop as ../4_langgraph_agent_react,
scoped to a single instruction. The replanner never reads the execution
transcript; it judges the SCREEN.
"""

from __future__ import annotations

from langchain.mcp import MCPAdapter
from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, StateGraph

from nodes import (
    make_execute_node,
    make_execute_subgraph,
    make_plan_node,
    make_replan_node,
    route_after_replan,
)
from state import PlanExecuteState


async def build_graph(mcp: MCPAdapter, operator: BaseChatModel, planner: BaseChatModel, omniparser_url: str):
    # Every server tool as a LangChain tool, schema taken from the server as-is.
    # The screenshot is the harness's job (nodes/common.py look()), not the model's.
    tools = [t for t in await mcp.list_tools() if t.name != "take_screenshot"]
    print(f"🔧 {len(tools)} tools (protocol {mcp.client.protocol_version}): {[t.name for t in tools]}")

    execute_subgraph = make_execute_subgraph(mcp, operator.bind_tools(tools), tools, omniparser_url)

    g = StateGraph(PlanExecuteState)
    g.add_node("plan", make_plan_node(mcp, planner, omniparser_url))
    g.add_node("execute", make_execute_node(execute_subgraph))
    g.add_node("replan", make_replan_node(mcp, planner, omniparser_url))

    g.set_entry_point("plan")
    g.add_edge("plan", "execute")
    g.add_edge("execute", "replan")
    g.add_conditional_edges("replan", route_after_replan, {"execute": "execute", END: END})
    return g.compile()
