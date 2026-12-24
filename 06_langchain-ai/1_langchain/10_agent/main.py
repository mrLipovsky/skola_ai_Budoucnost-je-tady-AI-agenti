import os
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from dotenv import load_dotenv

load_dotenv()

# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

# agent
agent = create_agent(
    name="karel",
    model=llm,
    tools=[],
    system_prompt="You are a helpful assistant. Be concise and accurate.",
)

conversation = {
    "messages": [
        {"role": "user", "content": "What is a price of MSFT?"},
    ]
}

# call model
res = agent.invoke(conversation)
print("---- Response ----")
print(res["messages"][-1].content)
