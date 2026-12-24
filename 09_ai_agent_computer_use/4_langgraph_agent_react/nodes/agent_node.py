"""agent: reason about the current screen, pick the next tool call (or stop)."""

from __future__ import annotations

from typing import Any, Callable, Coroutine

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from state import AgentState
from utils.screen_analyzer import format_elements_for_prompt
from utils.step_logger import log_agent_reasoning

# The pattern lives here. The DESKTOP lives on the server: which OS, which
# shortcuts, key names - that text arrives as MCP `instructions` and is appended
# below, so this prompt is the same whether the VM runs Windows or macOS.
SYSTEM_PROMPT = """You are a computer-use agent working in a ReAct loop: observe, act, verify.

HOW EACH TURN WORKS
- The screen is captured and analysed for you before every turn. You get an image
  (UI elements boxed and numbered) and a list of those elements with their CENTRE
  coordinates in screen pixels. Use those exact coordinates with the mouse tools.
- Choose ONE action per turn (one tool call), or none if the task is finished.
- After your action the screen is captured again and you see the result.

VERIFY, ALWAYS
- After typing: is the text visible where it should be?
- After clicking: did the expected change happen (window opened, menu shown, ...)?
- After a shortcut: did the app react?
- If it did not work, try a different approach — do not repeat the same failing action.

BE EFFICIENT
- Prefer keyboard shortcuts to hunting for buttons when both do the job.
- Check whether the thing you need is already open before opening it.
- Read the screen: if a dialog is waiting for input, deal with it first.

WHEN YOU ARE DONE
- Only when the result is VISIBLE on screen: reply with a one-line summary of what
  was achieved and make NO tool call. That ends the run.
- If you are stuck after several attempts, say what you tried and stop.

DESKTOP NOTES FROM THE SERVER
{instructions}"""


def make_agent_node(
    llm_with_tools: BaseChatModel, server_instructions: str
) -> Callable[[AgentState], Coroutine[Any, Any, dict[str, Any]]]:
    system = SystemMessage(content=SYSTEM_PROMPT.format(instructions=server_instructions or "(none)"))

    async def agent(state: AgentState) -> dict[str, Any]:
        iteration = state.get("iteration", 0) + 1
        print(f"\n🤖 agent: turn {iteration}/{state.get('max_iterations')}")

        screen = state.get("screen")
        messages = [system, *state["messages"]]

        # The current screen goes in as the LAST message of THIS request only —
        # it is not appended to state, so old screenshots never pile up.
        if screen is not None:
            content: list[dict[str, Any]] = [
                {"type": "text", "text": "CURRENT SCREEN:\n" + format_elements_for_prompt(screen)}
            ]
            if screen.model_image_b64:
                content.append(
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screen.model_image_b64}"}}
                )
            messages.append(HumanMessage(content=content))
        else:
            messages.append(HumanMessage(content="CURRENT SCREEN: unavailable."))

        response = await llm_with_tools.ainvoke(messages)

        if response.tool_calls:
            for tc in response.tool_calls:
                print(f"   🔧 {tc['name']}({tc['args']})")
        else:
            print(f"   💬 {str(response.content)[:300]}")

        log_agent_reasoning(
            messages=[response],
            has_tool_calls=bool(response.tool_calls),
            iteration=iteration,
            llm_request=messages,
            llm_response=response,
        )
        return {"messages": [response], "iteration": iteration}

    return agent
