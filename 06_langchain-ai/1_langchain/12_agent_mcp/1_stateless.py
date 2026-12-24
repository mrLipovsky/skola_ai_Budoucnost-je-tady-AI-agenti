import os
import sys
from pathlib import Path
from langchain_openai import ChatOpenAI
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning
from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from dotenv import load_dotenv
import asyncio

load_dotenv()

# MCP servers - the same "mcpServers" JSON as in Claude Desktop or Cursor.
#   calculator - our own tiny server, calculator_server.py
# A remote server is one more entry: "deepwiki": {"url": "https://mcp.deepwiki.com/mcp"}
MCP_CONFIG = {
    "mcpServers": {
        "calculator": {
            "command": sys.executable,  # the python of this project
            "args": [str(Path(__file__).parent / "calculator_server.py")],
            "env": {"FASTMCP_LOG_LEVEL": "WARNING"},  # keep the demo output clean
        },
    }
}


async def main():

    # The NORMAL usage: no `async with` around the run.
    # list_tools() connects, reads the tools, and disconnects again.
    # Later, every tool call connects by itself, calls the tool, and disconnects.
    #
    # That is fine here, because the calculator is STATELESS: multiply(512.25, 12)
    # and add(6147, 4.99) know nothing about each other. It does not matter if
    # they run in one session or in two.
    tools = await MCPAdapter(MCP_CONFIG).list_tools()
    print(f"{len(tools)} tools: {[t.name for t in tools]}")

    # model - gemma 4 (e4b) running locally in Unsloth Studio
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
            "You are an AI assistant with access to a calculator through tools. "
            "Do every calculation with the calculator tools, never in your head. "
            "When you have the answer, reply with a short final message."
        ),
    )

    conversation = {
        "messages": [
            {
                "role": "user",
                "content": (
                    "I buy 12 MSFT shares at 512.25 USD each, and the broker "
                    "charges a 4.99 USD fee. How much do I pay in total?"
                ),
            },
        ]
    }

    # streaming by agent steps (not individual tokens)
    async for step in agent.astream(conversation, stream_mode="updates"):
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
