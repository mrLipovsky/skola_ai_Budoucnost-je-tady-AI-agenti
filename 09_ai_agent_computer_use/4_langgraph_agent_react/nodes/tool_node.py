"""tools: run the tool calls from the last AI message, one ToolMessage each.

langgraph.prebuilt.ToolNode would do this too; this one is 30 lines so you can
see there is no magic, and it logs each execution with the screenshot the
model was looking at when it decided.
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import BaseTool

from state import AgentState
from utils.step_logger import log_tool_execution


class ToolNode:
    def __init__(self, tools: list[BaseTool]) -> None:
        self.tools_by_name = {t.name: t for t in tools}

    async def __call__(self, state: AgentState) -> dict[str, Any]:
        last = state["messages"][-1]
        if not isinstance(last, AIMessage) or not last.tool_calls:
            return {"messages": []}

        outputs: list[ToolMessage] = []
        for call in last.tool_calls:
            name, args = call["name"], call["args"]
            print(f"\n⚙️  {name}({args})")
            tool = self.tools_by_name.get(name)
            if tool is None:
                msg = ToolMessage(content=f"unknown tool {name!r}", name=name, tool_call_id=call["id"], status="error")
            else:
                try:
                    # Pass the whole tool call, not only its args: the MCP tool
                    # then returns a finished ToolMessage. A failed action (the
                    # server's isError) comes back as status="error" with the
                    # server's reason, so the model reads it and adapts.
                    msg = await tool.ainvoke(call)
                except Exception as exc:  # noqa: BLE001 - e.g. the server went away; the model gets the message
                    msg = ToolMessage(content=str(exc), name=name, tool_call_id=call["id"], status="error")
            print(f"   ↳ {msg.status}: {' '.join(msg.text.split())[:200]}")  # the server's JSON is indented

            screen = state.get("screen")
            log_tool_execution(name, args, msg.text, screen.screenshot_b64 if screen else None)
            outputs.append(msg)
        return {"messages": outputs}
