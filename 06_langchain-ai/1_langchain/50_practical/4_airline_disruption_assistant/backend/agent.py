"""Airline - a disruption assistant for passengers of a cancelled flight.

Storm days bring thousands of cancelled passengers at once. The agent
finds new flights, explains the EU261 rights, rebooks and files the
compensation claim - in one chat, with memory.

Two guardrails:
- the passenger must say YES before a ticket changes (consent),
- the law and the money are plain code (eu261.py), never the model.

Building blocks: custom tools (lesson 11) + memory (lesson 15)
+ human-in-the-loop middleware (lesson 30) - here the human is the customer.

One agent, two doors: main.py (the terminal) and server.py (the web UI).
Only the checkpointer differs.
"""

import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_openai import ChatOpenAI

from tools import TOOLS

load_dotenv()

# model - gemma 4 (e4b), asked for by ALIAS from the AI gateway
# (ai-gateway repo, litellm/ on :24000). The gateway decides which engine
# answers the alias - for unsloth-gemma4-e4b that is Unsloth Studio.
# in a container, the environment sets these (see ../k8s/backend.yaml)
llm = ChatOpenAI(
    model=os.environ.get("MODEL_NAME", "unsloth-gemma4-e4b"),
    base_url=os.environ.get("LITELLM_BASE_URL", "http://localhost:24000/v1"),
    api_key=os.environ.get("LITELLM_API_KEY", "sk-litellm-master"),  # the gateway's master key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

SYSTEM_PROMPT = (
    "You are the disruption assistant of Moldau Air. A passenger's flight is "
    "cancelled. Look up the booking and the rebooking options, and suggest the "
    "option that best fits the passenger's plans. Rebook only the option the "
    "passenger picked. For money and rights, call check_compensation and repeat "
    "its numbers exactly - never calculate them yourself. Compensation is paid "
    "in money: never offer a voucher instead. A claim is filed only when "
    "file_compensation_claim returns filed: true - never say it is filed before "
    "that. Right after rebook_passenger, "
    "tell the passenger the new flight numbers and times. If rebook_passenger "
    "is rejected, the passenger said no: answer 'OK, your ticket stays as it "
    "is.' and ask which option they want instead. Talk to the passenger "
    "directly, in short sentences."
)

# the model reads this text after a "no" - say exactly what happened, or it makes up a reason
REJECT_MESSAGE = (
    "The passenger pressed NO on the confirmation screen. The ticket is NOT "
    "changed. Nothing went wrong in the system: the passenger said no. Tell the "
    "passenger that you did not change the ticket, and ask which option they want instead."
)


def build_agent(checkpointer):
    """main.py passes an InMemorySaver, server.py a SQLite or Postgres saver."""
    return create_agent(
        model=llm,
        tools=TOOLS,
        system_prompt=SYSTEM_PROMPT,
        middleware=[
            HumanInTheLoopMiddleware(
                interrupt_on={
                    # nobody gets a new ticket without saying yes
                    "rebook_passenger": {
                        "allowed_decisions": ["approve", "reject"],
                        "description": "Please confirm your new flight",
                    },
                },
            ),
        ],
        checkpointer=checkpointer,  # memory for the chat, and for the pause
    )
