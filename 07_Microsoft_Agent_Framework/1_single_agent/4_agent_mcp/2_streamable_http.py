import asyncio
import os
from agent_framework import Agent, MCPStreamableHTTPTool
from agent_framework.openai import OpenAIChatCompletionClient
import yfinance as yf
from dotenv import load_dotenv

load_dotenv()


async def main():

    # model - Gemma 4 26B, running locally in Unsloth Studio (see 0_model/unsloth)
    model = OpenAIChatCompletionClient(
        model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
        base_url="http://localhost:8888/v1",
        api_key=os.getenv("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    )

    # agent
    agent = Agent(
        client=model,
        instructions="You are an AI agent.",
        tools=MCPStreamableHTTPTool(  # Tools defined at agent creation
            name="Finance MCP Server",
            url="http://0.0.0.0:8002/mcp",
        ),
    )

    query = "What is a price of MSFT?"
    print(f"User: {query}")

    async with agent:
        # Sync
        result = await agent.run(query)
        print(f"Result: {result}\n")


if __name__ == "__main__":
    asyncio.run(main())
