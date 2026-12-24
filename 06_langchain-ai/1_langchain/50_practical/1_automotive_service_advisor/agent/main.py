"""Automotive - a dealership service advisor agent.

A customer writes to the service desk: a warning light, a trouble code,
"can I come next week?". The agent decodes the VIN, finds open recalls,
explains the code, books a slot - and returns a repair order as data.

Building blocks: custom tools (lesson 11) + structured output (lesson 13).

One run = one customer request, then the process exits. That is why it runs
as a Kubernetes Job: the web backend (../backend) starts one Job per request.
"""

import os
from typing import Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from tools import TOOLS

load_dotenv()


# --- the answer we want back: data for the DMS, not only a chat reply ------


class Concern(BaseModel):
    code: str = Field(description="The trouble code, for example P0420")
    meaning: str
    severity: Literal["low", "medium", "high"]
    safe_to_drive: bool


class RepairOrder(BaseModel):
    """A draft repair order for the dealer management system."""

    vehicle: str = Field(description="Year, make, model and engine")
    concerns: list[Concern]
    open_recalls: list[str] = Field(description="NHTSA campaign numbers to fix in this visit")
    appointment_id: str = Field(description="The appointment_id from book_service_appointment")
    appointment_slot: str = Field(description="The slot_id that was booked")
    estimate_eur: str = Field(description="Price range for the paid work only")
    reply_to_customer: str = Field(
        description="2-4 friendly sentences that answer every question of the customer"
    )


# model - gemma 4 (e4b), asked for by ALIAS from the AI gateway
# (ai-gateway repo, litellm/ on :24000). The gateway decides which engine
# answers the alias - for unsloth-gemma4-e4b that is Unsloth Studio.
# in a container, the environment sets these (see ../k8s/agent-job.yaml)
llm = ChatOpenAI(
    model=os.environ.get("MODEL_NAME", "unsloth-gemma4-e4b"),
    base_url=os.environ.get("LITELLM_BASE_URL", "http://localhost:24000/v1"),
    api_key=os.environ.get("LITELLM_API_KEY", "sk-litellm-master"),  # the gateway's master key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

agent = create_agent(
    model=llm,
    tools=TOOLS,
    system_prompt=(
        "You are the service advisor of Moravia Motors, a Volkswagen dealer in Brno. "
        "For every request: decode the VIN, check open recalls, look up every "
        "trouble code, then book the first free slot unless the customer asked for "
        "another day. Add every open recall to the same visit - recall work is free. "
        "If a code is not safe to drive, say so first. Never invent prices: use only "
        "the numbers from the tools. Call each tool only once. Do not ask questions."
    ),
    response_format=RepairOrder,
)

# the customer's message - a Kubernetes Job passes a new one in CUSTOMER_REQUEST
request = os.environ.get("CUSTOMER_REQUEST") or (
    "Hi, this is Jana Novakova. My Tiguan (VIN 3VV2B7AX8KM123456) has the check "
    "engine light on and my code reader shows P0420. Is it safe to drive? Can I "
    "bring it in next week? And please check if there is any recall on my car."
)


def print_step(message) -> None:
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            print(f"  -> {call['name']}({call['args']})")
    elif isinstance(message, ToolMessage):
        print(f"  <- {message.name}: {message.content[:160]}")


print(f"CUSTOMER: {request}\n")
print("AGENT STEPS:")
result = None
for update in agent.stream(
    {"messages": [{"role": "user", "content": request}]},
    config={"recursion_limit": 25},
    stream_mode="updates",
):
    for node_output in update.values():
        for message in (node_output or {}).get("messages", []):
            print_step(message)
        if node_output and "structured_response" in node_output:
            result = node_output["structured_response"]

if result is None:  # exit code 1 -> a Kubernetes Job counts a failure and retries
    raise SystemExit("ERROR: the agent returned no RepairOrder")

print("\nREPAIR ORDER (structured output):")
print(result.model_dump_json(indent=2))

# started by the web backend? Then send the answer back to it. The token proves
# that this is the Job the backend started. A failed POST = exit code 1 = a retry.
if os.environ.get("RESULT_URL"):
    httpx.post(
        os.environ["RESULT_URL"],
        json=result.model_dump(),
        headers={"X-Result-Token": os.environ.get("RESULT_TOKEN", "")},
        timeout=30,
    ).raise_for_status()
    print(f"sent to {os.environ['RESULT_URL']}")
