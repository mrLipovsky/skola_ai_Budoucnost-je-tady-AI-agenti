import asyncio
import os
from agent_framework import Agent, MCPStdioTool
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
        # When a tool fails, send the error text back to the model, so it can fix
        # its next call (for example: 'pass "e113" as the target'). Without it the
        # model sees only "tool failed", and MAF stops after 3 failures in a row.
        function_invocation_configuration={"include_detailed_errors": True},
    )

    # agent
    agent = Agent(
        client=model,
        instructions="You are an AI agent.",
        tools=[
            MCPStdioTool(
                name="Playwright MCP Server",
                command="npx",
                args=["@playwright/mcp@latest"],
            )
        ],
    )

    query = "Find on the web: What is a price of MSFT?"
    print(f"User: {query}")

    async with agent:
        # Sync
        result = await agent.run(query)
        print(f"Result: {result}\n")


if __name__ == "__main__":
    asyncio.run(main())
