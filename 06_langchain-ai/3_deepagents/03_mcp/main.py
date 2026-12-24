import asyncio
import sys
from pathlib import Path

from langchain_core.messages import ToolMessage
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning

from deepagents import create_deep_agent
from model import get_model

SERVER_PATH = Path(__file__).parent / "server.py"


async def main():
    # The adapter launches server.py as a subprocess (stdio transport) and
    # exposes its MCP tools as regular LangChain tools.
    mcp = MCPAdapter(
        {
            "mcpServers": {
                "currency": {
                    "command": sys.executable,
                    "args": [str(SERVER_PATH)],
                    "env": {"FASTMCP_LOG_LEVEL": "WARNING"},  # keep the output clean
                },
            }
        }
    )

    # The whole run stays inside `async with`: one server process and one MCP
    # session, reused by every tool call (same rule as 1_langchain/12_agent_mcp).
    async with mcp:
        mcp_tools = await mcp.list_tools()
        print(f"MCP tools loaded: {[t.name for t in mcp_tools]}")

        llm = get_model()

        # MCP tools plug into a deep agent exactly like custom @tool functions.
        # NOTE: MCP tools are async -> use ainvoke/astream, not invoke/stream.
        agent = create_deep_agent(
            model=llm,
            tools=mcp_tools,
            system_prompt=(
                "You are a financial assistant. Use the currency tools for any "
                "conversion - never calculate exchange rates yourself."
            ),
        )

        async for step in agent.astream(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": "How much is 250 EUR in CZK, and 5000 JPY in GBP?",
                    }
                ]
            },
            stream_mode="updates",
            config={"recursion_limit": 50},  # fail fast if a local model gets stuck
        ):
            for node_name, node_output in step.items():
                messages = (node_output or {}).get("messages", [])
                if not messages:
                    continue  # a middleware hook (before_agent, after_agent) - no messages
                print(f"\n===== Step: {node_name} =====")
                for message in messages:
                    tool_calls = getattr(message, "tool_calls", None)
                    if tool_calls:
                        for tool_call in tool_calls:
                            print(f"  Tool Call: {tool_call['name']}({tool_call['args']})")
                    elif isinstance(message, ToolMessage):
                        # MCP tools return content blocks -> .text joins them
                        print(f"  Tool Result: {message.text[:200]}")
                    elif getattr(message, "content", None):
                        print(f"  Response: {message.content}")


if __name__ == "__main__":
    asyncio.run(main())
