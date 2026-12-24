"""Banking - a fraud alert triage agent for the bank's fraud team.

The monitoring system raises alerts all night. Most are false positives.
The agent collects the evidence for one alert, gives a verdict as data,
and proposes the action. Blocking a card waits for a human analyst.

Building blocks: custom tools (lesson 11) + structured output (lesson 13)
+ human-in-the-loop middleware and a checkpointer (lesson 30)
+ streaming by steps (lesson 12) - printed as an audit trail.

One agent, three doors: main.py (an analyst in the terminal), night_run.py
(the CronJob at 02:00) and server.py (the fraud queue in the browser).
"""

import os
from typing import Literal

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from tools import TOOLS

load_dotenv()


class TriageReport(BaseModel):
    """The verdict on one alert, saved in the case management system."""

    alert_id: str
    verdict: Literal["fraud", "genuine", "unclear"]
    risk: Literal["low", "medium", "high"]
    evidence: list[str] = Field(description="3-6 facts from the tools, with exact numbers")
    actions_taken: list[str] = Field(description="Tools that changed something, and the result")
    next_step: str = Field(description="What a human must do next")


# model - gemma 4 (e4b), asked for by ALIAS from the AI gateway
# (ai-gateway repo, litellm/ on :24000). The gateway decides which engine
# answers the alias - for unsloth-gemma4-e4b that is Unsloth Studio.
# in a container, the environment sets these (see ../k8s/)
llm = ChatOpenAI(
    model=os.environ.get("MODEL_NAME", "unsloth-gemma4-e4b"),
    base_url=os.environ.get("LITELLM_BASE_URL", "http://localhost:24000/v1"),
    api_key=os.environ.get("LITELLM_API_KEY", "sk-litellm-master"),  # the gateway's master key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

SYSTEM_PROMPT = (
    "You are the fraud triage assistant of the card fraud team at Vltava Bank. "
    "For an alert: get the alert, then the customer profile, the recent "
    "transactions, the login events, and check every merchant of the flagged "
    "transactions. Then decide. Fraud: call block_card. Genuine: call "
    "close_alert. Unclear: change nothing and recommend a call to the customer. "
    "Every piece of evidence must come from a tool, with the exact numbers. "
    "If the analyst rejects a tool call, never call that tool again: follow "
    "the analyst's note instead. Do not ask questions."
)


def build_agent(checkpointer):
    """main.py passes an InMemorySaver; night_run.py and server.py share one SQLite or Postgres saver."""
    return create_agent(
        model=llm,
        tools=TOOLS,
        system_prompt=SYSTEM_PROMPT,
        response_format=TriageReport,
        middleware=[
            HumanInTheLoopMiddleware(
                interrupt_on={
                    # blocking a card hurts a real customer if we are wrong
                    "block_card": {
                        "allowed_decisions": ["approve", "edit", "reject"],
                        "description": "Blocking a card needs a fraud analyst",
                    },
                    # read tools and close_alert run without a stop
                },
            ),
        ],
        checkpointer=checkpointer,  # needed to pause and resume
    )
