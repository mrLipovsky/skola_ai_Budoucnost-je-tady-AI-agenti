import asyncio
import os
from agent_framework import Message
from agent_framework.openai import OpenAIChatCompletionClient

from dotenv import load_dotenv

load_dotenv()


async def main():
    # OpenAIChatCompletionClient = the Chat Completions API (/v1/chat/completions),
    # which every OpenAI-compatible server has. OpenAIChatClient calls OpenAI's own
    # Responses API (/v1/responses) - see the openai folder.
    client = OpenAIChatCompletionClient(
        # os.environ[...], not os.getenv(...): with api_key=None the client falls
        # back to OPENAI_API_KEY and would send YOUR OPENAI KEY to Hugging Face.
        api_key=os.environ["HF_TOKEN"],
        base_url="https://router.huggingface.co/v1",
        model="openai/gpt-oss-20b:groq",
    )

    messages = [
        Message(role="system", contents=["You are a helpful assistant."]),
        Message(role="user", contents=["Tell me a joke."]),
    ]

    response = await client.get_response(messages)
    print(response.messages[0].text)


if __name__ == "__main__":
    asyncio.run(main())
