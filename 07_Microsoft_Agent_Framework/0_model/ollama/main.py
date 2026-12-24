import asyncio
from agent_framework import Message
from agent_framework.openai import OpenAIChatCompletionClient

from dotenv import load_dotenv

load_dotenv()


async def main():
    # Ollama exposes an OpenAI-compatible server (default http://localhost:11434/v1).
    # Install Ollama, then pull and serve a model:
    #   ollama pull gemma4:e4b
    #   ollama serve        # (usually already running as a background service)
    # OpenAIChatCompletionClient = the Chat Completions API (/v1/chat/completions),
    # which every OpenAI-compatible server has. OpenAIChatClient calls OpenAI's own
    # Responses API (/v1/responses) - see the openai folder.
    client = OpenAIChatCompletionClient(
        api_key="none",  # just a placeholder, api_key is not used for local models
        base_url="http://localhost:11434/v1/",
        model="gemma4:e4b",
    )

    messages = [
        Message(role="system", contents=["You are a helpful assistant."]),
        Message(role="user", contents=["Tell me a joke."]),
    ]

    response = await client.get_response(messages)
    print(response.messages[0].text)


if __name__ == "__main__":
    asyncio.run(main())
