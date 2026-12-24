import asyncio
import os
from agent_framework import Agent
from agent_framework.openai import OpenAIChatCompletionClient
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()


class JokeOutput(BaseModel):
    joke: str
    category: str
    scale_of_funny: int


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
        tools=[],
    )

    query = "Tell me a joke."
    print(f"User: {query}")
    result = await agent.run(query, options={"response_format": JokeOutput})
    print(f"Result: {result}\n")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
