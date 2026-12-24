"""The ReAct graph: analyze -> agent -> tools -> analyze -> ... -> END.

    ┌─────────┐    ┌───────┐  tool calls  ┌───────┐
    │ analyze │───▶│ agent │─────────────▶│ tools │──┐
    └─────────┘    └───────┘              └───────┘  │
         ▲             │ no tool call                │
         │             ▼                             │
         │           [END]                           │
         └───────────────────────────────────────────┘

`analyze` runs before EVERY agent turn. The model never has to remember to
take a screenshot, and it can never act on a stale one.
"""

from __future__ import annotations

from typing import Literal

from langchain.mcp import MCPAdapter
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langgraph.graph import END, StateGraph

from nodes import ToolNode, make_agent_node, make_analyze_node
from state import AgentState


def route_after_agent(state: AgentState) -> Literal["tools", "__end__"]:
    last = state["messages"][-1]
    if not (isinstance(last, AIMessage) and last.tool_calls):
        return END  # the model answered without a tool call: it is done (or stuck)
    if state.get("iteration", 0) >= state.get("max_iterations", 15):
        print(f"\n⏰ reached max iterations ({state.get('max_iterations')})")
        return END
    return "tools"


async def build_graph(mcp: MCPAdapter, llm: BaseChatModel, omniparser_url: str):
    # Every server tool as a LangChain tool, schema taken from the server as-is.
    # The screenshot is taken by the harness, not by the model — leave it out
    # of the model's tool list so it does not waste turns on it.
    tools = [t for t in await mcp.list_tools() if t.name != "take_screenshot"]
    print(f"🔧 {len(tools)} tools (protocol {mcp.client.protocol_version}): {[t.name for t in tools]}")

    llm_with_tools = llm.bind_tools(tools)

    g = StateGraph(AgentState)
    g.add_node("analyze", make_analyze_node(mcp, omniparser_url))
    # Server-provided guidance (which OS, which shortcuts) arrives with
    # server/discover. See ../2_mcp_cu_server/server.py.
    g.add_node("agent", make_agent_node(llm_with_tools, mcp.client.instructions))
    g.add_node("tools", ToolNode(tools))

    g.set_entry_point("analyze")
    g.add_edge("analyze", "agent")
    g.add_conditional_edges("agent", route_after_agent, {"tools": "tools", END: END})
    g.add_edge("tools", "analyze")
    return g.compile()
