#!/usr/bin/env python3
"""
Enhanced ReAct Agent Example: Computational Knowledge with Wolfram Alpha
Analyze astronomical data and create comparisons.

Prerequisites (both run before this script):
1. The AI gateway: ai-gateway repo, litellm/ on http://localhost:24000
2. The MCP tools server: cd ../1_mcp && uv run python server.py
"""

import asyncio
from dotenv import load_dotenv
from ...agents import ReActAgent

load_dotenv()


async def main():
    print("=== Enhanced ReAct Agent: Astronomical Distances ===")
    print("Analyze astronomical data using Wolfram Alpha\n")

    # Create agent with MCP tools
    agent = ReActAgent(name="Enhanced ReAct Assistant")

    try:
        # Connect to MCP server
        print("Connecting to MCP tools server...")
        await agent.connect()
        print("Connected successfully!\n")

        task = """Use Wolfram Alpha to:
        1. Find the distance from Earth to Mars in kilometers
        2. Find the speed of light in km/s
        3. Calculate how long light takes to travel from Earth to Mars
        4. Compare this to the distance to the Moon
        Save your calculations and comparisons to 'astronomical_distances.txt'"""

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