import asyncio
import os
from agent_framework import Message
from agent_framework.openai import OpenAIChatClient

from dotenv import load_dotenv

load_dotenv()


async def main():
    client = OpenAIChatClient(
        model="gpt-5.4-nano",
        api_key=os.getenv("OPENAI_API_KEY"),
    )

    messages = [
        Message(role="system", contents=["You are a helpful assistant."]),
        Message(role="user", contents=["Tell me a joke."]),
    ]

    response = await client.get_response(messages)
    print(response.messages[0].text)


if __name__ == "__main__":
    asyncio.run(main())
