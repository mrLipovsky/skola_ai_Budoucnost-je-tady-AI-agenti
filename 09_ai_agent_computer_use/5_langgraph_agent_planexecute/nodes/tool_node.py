"""execute_tools: run the tool calls of the last AI message."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import BaseTool

from state import PlanExecuteState
from utils.hierarchical_logger import get_hierarchical_logger


class ToolNode:
    def __init__(self, tools: list[BaseTool]) -> None:
        self.tools_by_name = {t.name: t for t in tools}

    async def __call__(self, state: PlanExecuteState) -> dict[str, Any]:
        last = state["messages"][-1] if state["messages"] else None
        if not isinstance(last, AIMessage) or not last.tool_calls:
            return {"messages": []}

        h = get_hierarchical_logger()
        outputs: list[ToolMessage] = []
        for call in last.tool_calls:
            name, args = call["name"], call["args"]
            print(f"   ⚙️  {name}({args})")
            tool = self.tools_by_name.get(name)
            if tool is None:
                msg = ToolMessage(content=f"unknown tool {name!r}", name=name, tool_call_id=call["id"], status="error")
            else:
                try:
                    # The whole tool call in -> a finished ToolMessage out. A
                    # failed action comes back as status="error" with the
                    # server's reason (see ../4_langgraph_agent_react/nodes/tool_node.py).
                    msg = await tool.ainvoke(call)
                except Exception as exc:  # noqa: BLE001
                    msg = ToolMessage(content=str(exc), name=name, tool_call_id=call["id"], status="error")
            print(f"      ↳ {msg.status}: {' '.join(msg.text.split())[:200]}")  # the server's JSON is indented
            if h:
                h.log_action(
                    action_type=f"tool_{name}",
                    data={"tool": name, "args": args, "status": msg.status, "result": msg.text},
                )
            outputs.append(msg)
        return {"messages": outputs}
