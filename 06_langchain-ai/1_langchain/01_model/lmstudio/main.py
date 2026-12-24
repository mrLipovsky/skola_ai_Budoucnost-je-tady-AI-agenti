from langchain_openai import ChatOpenAI

# model - gemma 4 (e4b) running locally in LM Studio
# LM Studio exposes an OpenAI-compatible API at http://localhost:1234/v1
llm = ChatOpenAI(
    model="google/gemma-4-e4b",
    base_url="http://localhost:1234/v1",
    api_key="lmstudio",  # LM Studio does not require a real API key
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
