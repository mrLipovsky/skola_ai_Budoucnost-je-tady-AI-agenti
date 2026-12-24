import os
import sys
from pathlib import Path
from langchain_openai import ChatOpenAI
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning
from fastmcp.client.group import ClientGroup
from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from dotenv import load_dotenv
import asyncio

load_dotenv()

# Two MCP servers - the same "mcpServers" JSON as in Claude Desktop or Cursor.
#   playwright - a browser (same server as lesson 3)
#   calculator - our own tiny server, calculator_server.py
MCP_CONFIG = {
    "mcpServers": {
        "playwright": {
            "command": "npx",
            "args": ["@playwright/mcp@latest"],
            # By default FastMCP keeps a stdio server running after a session
            # ends, so the browser - and its page - would survive anyway.
            # That hides the mistake below. Off: session ends = server ends.
            "keep_alive": False,
        },
        "calculator": {
            "command": sys.executable,  # the python of this project
            "args": [str(Path(__file__).parent / "calculator_server.py")],
            "env": {"FASTMCP_LOG_LEVEL": "WARNING"},  # keep the demo output clean
        },
    }
}


async def navigate_then_snapshot(tools) -> str:
    """Open example.com, then ask the browser which page is open."""
    by_name = {t.name: t for t in tools}
    await by_name["playwright_browser_navigate"].ainvoke({"url": "https://example.com"})
    snapshot = await by_name["playwright_browser_snapshot"].ainvoke({})
    text = snapshot[0]["text"]  # MCP tools return content blocks
    return next(line.strip() for line in text.splitlines() if "Page URL" in line)


async def main():

    # ClientGroup = one MCP client (one session) per server.
    # It names every tool "<server>_<tool>" (playwright_browser_navigate,
    # calculator_multiply), and on each tool call it sends the call to the
    # server that owns the tool.
    # (MCPAdapter(MCP_CONFIG) also takes 2+ servers, but then FastMCP puts a
    # proxy server in between. ClientGroup talks to each server directly.)
    mcp = MCPAdapter(ClientGroup.from_config(MCP_CONFIG))
    tools = await mcp.list_tools()
    print(f"{len(tools)} tools, for example: {[t.name for t in tools[:3]]}")

    # Playwright is a STATEFUL server: the page that browser_navigate opens
    # lives in the MCP session. browser_snapshot sees it only in the SAME session.

    # 1. The normal usage from 1_stateless.py - no `async with`.
    #    Each tool call opens its own session, so it starts its own Playwright
    #    server with a new, empty browser. The snapshot sees an empty tab.
    print("No held session: ", await navigate_then_snapshot(tools))

    # 2. The same tools, inside `async with`: it opens one session per server
    #    and keeps it open. Each tool call reuses that session, so the page
    #    survives from one call to the next. The whole agent run stays inside.
    async with mcp:
        print("One held session:", await navigate_then_snapshot(tools))

        # model - gemma 4 (e4b) running locally in Unsloth Studio.
        # The browser tools return large page snapshots. That is fine here:
        # Unsloth serves e4b with a 128k context window.
        llm = ChatOpenAI(
            model="unsloth/gemma-4-E4B-it-qat-GGUF",
            base_url="http://localhost:8888/v1",
            api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
            max_tokens=8192,  # thinking spends the same budget as the answer
        )

        # agent
        agent = create_agent(
            llm,
            tools=tools,
            system_prompt=(
                "You are an AI assistant with access to a web browser and a "
                "calculator through tools. You cannot answer questions about live "
                "data (such as current stock prices) from memory. Use the browser "
                "tools to navigate to a page and read the information you need. "
                "Do every calculation with the calculator tools, never in your "
                "head. When you have the answer, reply with a short final message."
            ),
        )

        conversation = {
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "What is the current price of MSFT stock, and how much do "
                        "12 shares cost?"
                    ),
                },
            ]
        }

        # Guard against a confused local model looping forever on the browser.
        config = {"recursion_limit": 25}

        # call model
        # res = await agent.ainvoke(conversation, config=config)
        # print("---- Response ----")
        # print(res)

        # streaming by agent steps (not individual tokens)
        async for step in agent.astream(
            conversation, config=config, stream_mode="updates"
        ):
            for node_name, node_output in step.items():
                print(f"\n{'='*60}")
                print(f"Step: {node_name}")
                print(f"{'='*60}")

                messages = node_output.get("messages", [])
                for message in messages:
                    print(f"  Type: {type(message).__name__}")

                    # AI message with tool calls
                    if hasattr(message, "tool_calls") and message.tool_calls:
                        print("  Tool Calls:")
                        for tool_call in message.tool_calls:
                            print(f"    - {tool_call['name']}({tool_call['args']})")

                    # Tool response (MCP tools return content blocks -> .text)
                    if isinstance(message, ToolMessage):
                        print(f"  Tool Result: {message.text[:300]}")

                    # Final AI response (no tool calls)
                    if (
                        hasattr(message, "content")
                        and message.content
                        and not isinstance(message, ToolMessage)
                    ):
                        if not (hasattr(message, "tool_calls") and message.tool_calls):
                            print(f"  Response: {message.content}")


if __name__ == "__main__":
    asyncio.run(main())
