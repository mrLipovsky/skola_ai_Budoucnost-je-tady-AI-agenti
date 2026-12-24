"""The shopping assistant in the terminal - the agent itself is in agent.py.

    uv run main.py          # chat with the assistant
    uv run main.py --demo   # play a scripted 5-message conversation

The web server (server.py) runs the same agent for the shop UI.
"""

import asyncio
import sys
from pathlib import Path

from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from agent import build_agent

STORE_SERVER = Path(__file__).parent.parent / "store_mcp_server"

DEMO = [
    "Hi! I need trail running shoes for a muddy autumn race. I wear US 9.5 and my budget is 150 EUR.",
    "Do the cheaper ones come in blue?",
    "Great, put them in my cart - blue, in my size.",
    "And if they don't fit, can I send them back?",
    "OK, show me my cart please.",
]


async def main():
    # The shop's MCP server. Here it runs on stdio as its own uv project.
    # The web server (server.py) reaches it as a URL instead:
    #   "store": {"url": "http://localhost:8020/mcp", "headers": {"X-Shopper-Id": ...}}
    # One server = tool names stay as the server wrote them (get_product, ...).
    mcp_config = {
        "mcpServers": {
            "store": {
                "command": "uv",
                "args": ["run", "--directory", str(STORE_SERVER), "server.py"],
                "env": {"FASTMCP_LOG_LEVEL": "WARNING"},  # keep the demo output clean
            },
        }
    }

    # ONE session for the whole chat: over stdio the cart lives in this one server
    # process (same reason as the Playwright browser in lesson 12). The whole chat
    # runs inside this `async with`, so every tool call reuses that session.
    async with MCPAdapter(mcp_config) as mcp:
        agent = build_agent(await mcp.list_tools(), InMemorySaver())

        # one shopper = one thread. A new thread_id = a new, empty conversation.
        config = {"configurable": {"thread_id": "shopper-42"}, "recursion_limit": 25}

        messages = DEMO if "--demo" in sys.argv else None
        turn = 0
        while True:
            if messages is not None:
                if turn == len(messages):
                    break
                text = messages[turn]
                print(f"\nYOU: {text}")
            else:
                text = input("\nYOU: ").strip()
                if text in ("", "exit", "quit"):
                    break
            turn += 1

            # we send ONLY the new message - the checkpointer adds the history
            async for update in agent.astream(
                {"messages": [{"role": "user", "content": text}]},
                config=config,
                stream_mode="updates",
            ):
                for node_output in update.values():
                    for message in (node_output or {}).get("messages", []):
                        print_step(message)


def print_step(message) -> None:
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            print(f"  -> {call['name']}({call['args']})")
        if message.content and not message.tool_calls:
            print(f"ASSISTANT: {message.text}")
    elif isinstance(message, ToolMessage):
        print(f"  <- {message.name}: {message.text[:140]}")


if __name__ == "__main__":
    asyncio.run(main())
