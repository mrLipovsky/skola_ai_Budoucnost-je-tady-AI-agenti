import os
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv

load_dotenv()

# model - gemma 4 (e4b) running locally in Unsloth Studio
# Unsloth exposes an OpenAI-compatible API at http://localhost:8888/v1
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth DOES need a real key
    # Thinking spends the same budget as the answer. Too small = empty reply.
    max_tokens=8192,
)

conversation = [
    {"role": "system", "content": "You are AI assistant"},
    {"role": "user", "content": "Hi, I am Lukas"},
    {"role": "assistant", "content": "Hello Lukas, how can I assist you today?"},
    {
        "role": "user",
        "content": "What is a good name for a company that makes colorful socks?",
    },
]

# call model
# res = llm.invoke(conversation)
# print("---- Response ----")
# print(type(res))
# print(res.content)

# streaming response
print("---- Streaming Response ----")
for chunk in llm.stream(conversation):
    print(chunk.text, end="", flush=True)
