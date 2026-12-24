import asyncio
import os
from agent_framework import Agent
from agent_framework.openai import OpenAIChatCompletionClient
from agent_framework import Message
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
        tools=[],
    )

    # Conversation Multi-Turn session
    session = agent.create_session()

    # Chat messages
    messages = [
        Message(role="system", contents=["You are AI Assistant."]),
        Message(role="user", contents=["Hey my name is Lukas. Tell me a joke."]),
    ]
    result = await agent.run(messages, session=session)
    print(f"Result: {result}\n")

    messages = [
        Message(role="user", contents=["What is my name?"]),
    ]
    result = await agent.run(messages, session=session)
    print(f"Result: {result}\n")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
