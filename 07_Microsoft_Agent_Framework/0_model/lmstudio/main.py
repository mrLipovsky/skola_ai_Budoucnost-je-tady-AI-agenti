import asyncio
import os
from agent_framework import Message
from agent_framework.openai import OpenAIChatCompletionClient

from dotenv import load_dotenv

load_dotenv()


async def main():
    # LM Studio exposes an OpenAI-compatible server (default http://localhost:1234/v1).
    # Start it headless and load the model with the `lms` CLI:
    #   lms server start
    #   lms load google/gemma-4-e4b
    # OpenAIChatCompletionClient = the Chat Completions API (/v1/chat/completions),
    # which every OpenAI-compatible server has. OpenAIChatClient calls OpenAI's own
    # Responses API (/v1/responses) - see the openai folder.
    client = OpenAIChatCompletionClient(
        api_key="none",  # just a placeholder, api_key is not used for local models
        base_url="http://localhost:1234/v1/",
        model="google/gemma-4-e4b",
    )

    messages = [
        Message(role="system", contents=["You are a helpful assistant."]),
        Message(role="user", contents=["Tell me a joke."]),
    ]

    response = await client.get_response(messages)
    print(response.messages[0].text)


if __name__ == "__main__":
    asyncio.run(main())
