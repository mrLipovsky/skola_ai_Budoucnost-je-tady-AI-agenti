import asyncio
import os
from agent_framework import Message
from agent_framework.openai import OpenAIChatCompletionClient

from dotenv import load_dotenv

load_dotenv()


async def main():
    # Unsloth Studio exposes an OpenAI-compatible server at http://localhost:8888/v1.
    # Load the model in Studio first (Models -> Hub).
    #
    # OpenAIChatCompletionClient calls the Chat Completions API (/v1/chat/completions).
    # Do NOT use OpenAIChatClient here: it calls the Responses API and expects the server
    # to keep the chat history (previous_response_id). Unsloth does not keep it.
    client = OpenAIChatCompletionClient(
        model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
        base_url="http://localhost:8888/v1",
        api_key=os.getenv("UNSLOTH_API_KEY"),  # Unsloth DOES need a real key
    )

    messages = [
        Message(role="system", contents=["You are a helpful assistant."]),
        Message(role="user", contents=["Tell me a joke."]),
    ]

    # call model
    response = await client.get_response(messages)
    print("---- Response ----")
    print(response.messages[0].text)

    # streaming response
    print("\n---- Streaming Response ----")
    async for update in client.get_response(messages, stream=True):
        print(update.text, end="", flush=True)
    print()


if __name__ == "__main__":
    asyncio.run(main())
