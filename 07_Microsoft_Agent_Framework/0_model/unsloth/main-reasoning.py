import asyncio
import os
from agent_framework import Content, Message
from agent_framework.openai import OpenAIChatCompletionClient

from dotenv import load_dotenv

load_dotenv()


# Unsloth sends the model's thinking in a `reasoning_content` field. That field is not
# in the official OpenAI spec, so OpenAIChatCompletionClient DROPS it (the same as
# ChatOpenAI in LangChain). The `response_parser` hook gets it back: the client calls it
# once per reply (or once per stream chunk) with the raw OpenAI message and the parsed
# contents, and uses the list it returns.
def keep_reasoning(message, contents: list[Content]) -> list[Content]:
    thinking = (message.model_extra or {}).get("reasoning_content")
    if thinking:
        contents.insert(0, Content.from_text_reasoning(text=thinking))
    return contents


async def main():
    client = OpenAIChatCompletionClient(
        model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
        base_url="http://localhost:8888/v1",
        api_key=os.getenv("UNSLOTH_API_KEY"),
        response_parser=keep_reasoning,
    )

    messages = [
        Message(
            role="user",
            contents=["A farmer has 17 sheep. All but 9 run away. How many are left?"],
        ),
    ]

    # call model - the thinking is a "text_reasoning" content, the answer is "text"
    response = await client.get_response(messages)
    for content in response.messages[0].contents:
        if content.type == "text_reasoning":
            print("---- Thinking ----")
            print(content.text)
        elif content.type == "text":
            print("---- Answer ----")
            print(content.text)

    # streaming response - thinking chunks come first, then answer chunks
    print("\n---- Streaming Thinking ----")
    answer_started = False
    async for update in client.get_response(messages, stream=True):
        for content in update.contents:
            if content.type == "text_reasoning":
                print(content.text, end="", flush=True)
            elif content.type == "text" and content.text:
                if not answer_started:
                    print("\n---- Streaming Answer ----")
                    answer_started = True
                print(content.text, end="", flush=True)
    print()


if __name__ == "__main__":
    asyncio.run(main())
