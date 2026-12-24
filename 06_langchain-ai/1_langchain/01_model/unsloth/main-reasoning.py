import os
from langchain_deepseek import ChatDeepSeek
from dotenv import load_dotenv

load_dotenv()

# ChatOpenAI follows the official OpenAI spec only, so it DROPS the
# `reasoning_content` field that Unsloth sends. ChatDeepSeek reads that field,
# and it works with any server that sends it - not only with DeepSeek.
llm = ChatDeepSeek(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    api_base="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),
    max_tokens=8192,
)

question = "A farmer has 17 sheep. All but 9 run away. How many are left?"

# call model - the thinking lands in additional_kwargs, the answer in content
res = llm.invoke(question)
print("---- Thinking ----")
print(res.additional_kwargs.get("reasoning_content"))
print("---- Answer ----")
print(res.content)

# streaming response - thinking chunks come first, then answer chunks
print("\n---- Streaming Thinking ----")
answer_started = False
for chunk in llm.stream(question):
    thinking = chunk.additional_kwargs.get("reasoning_content")
    if thinking:
        print(thinking, end="", flush=True)
    elif chunk.text:
        if not answer_started:
            print("\n---- Streaming Answer ----")
            answer_started = True
        print(chunk.text, end="", flush=True)
