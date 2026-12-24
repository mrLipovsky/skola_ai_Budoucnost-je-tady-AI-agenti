"""@dynamic_prompt - the context picks the system prompt, before every model call.

system_prompt="..." in create_agent is one fixed text for every user. With
@dynamic_prompt your function builds the system prompt again before EVERY model
call, and it can read the context through request.runtime.context.

    @dynamic_prompt
    def per_user(request: ModelRequest) -> str:
        return f"Answer in {request.runtime.context.language}."

    create_agent(..., middleware=[per_user], context_schema=Context)

    uv run 2_dynamic_prompt.py
"""

import os
from dataclasses import dataclass
from datetime import date

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain.tools import tool
from langchain_openai import ChatOpenAI

load_dotenv()


@dataclass
class Context:
    user_name: str
    language: str  # answer in this language
    level: str  # "beginner" or "expert"


LEVELS = {
    "beginner": "Explain it with one everyday comparison and no technical words.",
    "expert": "Use the exact technical terms.",
}


@dynamic_prompt
def per_user(request: ModelRequest) -> str:
    ctx = request.runtime.context
    prompt = (
        f"You are a friendly tutor. The user is {ctx.user_name}. "
        f"Always answer in {ctx.language}, in two sentences at most. "
        f"{LEVELS[ctx.level]} "
        "Call the today tool only when the user asks for the date."
    )
    print(f"    system prompt -> {prompt}")  # shows WHEN it runs: before each model call
    return prompt


@tool
def today() -> str:
    """Return today's date."""
    return date.today().strftime("%A, %d %B %Y")


# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

agent = create_agent(
    model=llm,
    tools=[today],
    middleware=[per_user],  # it sets the system prompt, so no system_prompt= here
    context_schema=Context,
)

JANA = Context(user_name="Jana", language="German", level="beginner")
PETR = Context(user_name="Petr", language="English", level="expert")


def title(text: str) -> None:
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


def ask(text: str, context: Context) -> None:
    print(f"\n[{context.user_name}] YOU: {text}")
    result = agent.invoke({"messages": [{"role": "user", "content": text}]}, context=context)
    for message in result["messages"]:
        for call in getattr(message, "tool_calls", []):
            print(f"    tool call -> {call['name']}({call['args']})")
    print(f"AGENT: {result['messages'][-1].text}")


# --- 1. Same question, two contexts, two prompts --------------------------------
title("1) The same question - Jana (German, beginner) and Petr (English, expert)")

ask("What is a database index?", JANA)
ask("What is a database index?", PETR)

# --- 2. A tool call means two model calls ---------------------------------------
title("2) With a tool call the turn has 2 model calls, so the prompt is built 2 times")

ask("What day is it today?", PETR)

print(
    "\nTakeaway: one agent, a different system prompt for every user. The function "
    "runs before every model call, not once per invoke."
)
