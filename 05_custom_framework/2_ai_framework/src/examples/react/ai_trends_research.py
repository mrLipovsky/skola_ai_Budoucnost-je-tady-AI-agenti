#!/usr/bin/env python3
"""
ReAct Agent Example: Web Search and Analysis
Research current AI trends and create a summary.

Prerequisites (both run before this script):
1. The AI gateway: ai-gateway repo, litellm/ on http://localhost:24000
2. The MCP tools server: cd ../1_mcp && uv run python server.py
"""

import asyncio
from dotenv import load_dotenv
from ...agents import ReActAgent

load_dotenv()


async def main():
    print("=== ReAct Agent: AI Trends Research ===")
    print("Research current AI trends and create a summary\n")

    # Create agent with MCP tools
    agent = ReActAgent(name="ReAct Assistant")

    try:
        # Connect to MCP server
        print("Connecting to MCP tools server...")
        await agent.connect()
        print("Connected successfully!\n")

        task = """Search for the latest trends in artificial intelligence in 2024.
        Create a summary file 'ai_trends_2024.txt' with:
        1. Top 3 trends you found
        2. A brief description of each trend
        3. Why these trends are significant"""

        result = await agent.execute(task)
        print(f"Success: {result.success}")
        print(f"Result: {result.result}")
        print(f"Reasoning: {result.reasoning}")
        print(f"Actions taken: {result.actions_taken}")
        if result.error:
            print(f"Error: {result.error}")

    except Exception as e:
        print(f"Error: {e}")
    finally:
        # Disconnect from MCP server
        await agent.disconnect()
        print("\nDisconnected from MCP server")


if __name__ == "__main__":
    asyncio.run(main())
