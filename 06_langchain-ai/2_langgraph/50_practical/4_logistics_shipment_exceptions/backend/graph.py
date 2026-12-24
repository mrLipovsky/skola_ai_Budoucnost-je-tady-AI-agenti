"""Logistics - one carrier exception (a delay, a failed delivery, a customs hold) as a LangGraph graph.

    triage ─ gather ─┬─ plan ── check ─┬─ act ── END          plan = the model, check = code
                     │    ▲            │
                     │    └─ problems ─┤  (at most 3 plans)
                     │                 │
                     └─────────────────┴─ escalate ── act      escalate = interrupt(): ops decides

- the model proposes; code decides if the plan is allowed (rules.py): the
  deadline, the money limit, cooling, weight, the time in the customer message
- a plan that breaks a rule goes back to the model WITH the problems - a loop
  in the graph, not a retry around it
- 3 failed plans, or a temperature alarm: a person decides. The run waits in
  the checkpoint store, not in a process
- one event = one thread (thread_id = event_id). A worker that dies in the
  middle loses nothing: the next worker goes on from the last saved step

main.py (the terminal) and worker.py (the Celery queue worker) run the same graph.
"""

import operator
import os
from functools import cache
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field

import rules

load_dotenv()

MAX_PLANS = 3


class Plan(BaseModel):
    option_id: str = Field(description="The id of exactly ONE option from the list")
    reason: str = Field(description="One sentence: why this option is the best")
    customer_message: str = Field(description="2-3 sentences to the customer: what happened, what we do now, "
                                              "and the new delivery time as HH:MM on YYYY-MM-DD")


@cache
def planner():
    """Built on the first plan, not at import: the API imports this file only to READ runs,
    and it has no model key at all - only the workers call the model."""
    # model - gemma 4 (e4b), asked for by ALIAS from the AI gateway
    # (ai-gateway repo, litellm/ on :24000). The gateway decides which engine
    # answers the alias - for unsloth-gemma4-e4b that is Unsloth Studio.
    # in a container, the environment sets these (see ../k8s/settings.yaml)
    llm = ChatOpenAI(
        model=os.environ.get("MODEL_NAME", "unsloth-gemma4-e4b"),
        base_url=os.environ.get("LITELLM_BASE_URL", "http://localhost:24000/v1"),
        api_key=os.environ.get("LITELLM_API_KEY", "sk-litellm-master"),  # the gateway's master key
        max_tokens=8192,  # thinking spends the same budget as the answer
        # a dropped connection must fail, not hang. 3 plans x 60 s x 2 tries stays below the queue's
        # visibility timeout (worker.py) - else Redis hands the same event to a second worker
        timeout=60,
        max_retries=1,
    )
    return llm.with_structured_output(Plan, method="function_calling")


class ExceptionState(TypedDict, total=False):
    event: dict  # event_id, shipment_id, code, text, received
    shipment: dict
    options: list[dict]
    escalate: str  # why a person must decide - empty if the agent may plan
    plan: dict  # the newest plan
    plans: Annotated[list[dict], operator.add]  # every checked plan, with its problems
    decision: dict  # what we do: option_id, customer_message, by ("agent" or "ops")
    outcome: dict


def triage(state: ExceptionState) -> dict:
    return {"escalate": rules.triage(state["event"]) or ""}


def gather(state: ExceptionState) -> dict:
    shipment_id = state["event"]["shipment_id"]
    return {"shipment": rules.SHIPMENTS[shipment_id], "options": rules.OPTIONS[shipment_id]}


def plan(state: ExceptionState) -> dict:
    options = "\n".join(f"- {o['id']}: {o['text']}. Arrives {o['eta'] or 'never'}. Costs {o['cost_eur']} EUR."
                        for o in state["options"])
    earlier = "".join(f"\nEarlier plan '{p['option_id']}' was REJECTED: {' '.join(p['problems'])}"
                      for p in state.get("plans", []))
    proposal = planner().invoke([
        ("system", "You are the exceptions desk of Danube Freight, a road-freight company. A carrier reported "
                   "a problem with a shipment. Pick the ONE option that keeps the customer's deadline at the "
                   f"lowest cost. You may spend at most {rules.AUTO_LIMIT_EUR} EUR alone. Never pick an option "
                   "that was rejected before."),
        ("user", f"Now: {state['event']['received']}. Event {state['event']['code']}: {state['event']['text']}\n\n"
                 f"Shipment: {state['shipment']}\n\n"
                 f"Options:\n{options}{earlier}"),
    ])
    return {"plan": proposal.model_dump()}


def check(state: ExceptionState) -> dict:
    problems = rules.check(state["shipment"], state["options"], state["plan"])
    checked = {**state["plan"], "problems": problems}
    if problems:
        return {"plans": [checked]}
    return {"plans": [checked], "decision": {**state["plan"], "by": "agent"}}


def after_check(state: ExceptionState) -> str:
    if "decision" in state:
        return "act"
    return "escalate" if len(state["plans"]) >= MAX_PLANS else "plan"


def escalate(state: ExceptionState) -> dict:
    why = state["escalate"] or f"{MAX_PLANS} plans broke the rules."
    # the run stops HERE and is saved. The worker is free for the next event. Days later,
    # Command(resume=...) from the ops UI goes on from this line - on any worker
    answer = interrupt({"why": why, "options": state["options"], "plans": state.get("plans", [])})
    option = next(o for o in state["options"] if o["id"] == answer["option_id"])
    message = (f"Update on your shipment {state['event']['shipment_id']}: {option['text']}."
               + (f" New delivery time: {option['eta'][11:16]} on {option['eta'][:10]}." if option["eta"] else "")
               + (f" {answer['note']}" if answer.get("note") else ""))
    return {"decision": {"option_id": option["id"], "reason": answer.get("note") or why,
                         "customer_message": message, "by": "ops"}}


def act(state: ExceptionState) -> dict:
    # in real life: book the carrier, send the e-mail. Here: write down what we would do
    decision = state["decision"]
    option = next(o for o in state["options"] if o["id"] == decision["option_id"])
    return {"outcome": {"booked": option["text"], "cost_eur": option["cost_eur"], "eta": option["eta"],
                        "by": decision["by"], "customer_message": decision["customer_message"],
                        "plans_tried": len(state.get("plans", []))}}


def build_graph(checkpointer):
    graph = StateGraph(ExceptionState)
    for node in (triage, gather, plan, check, escalate, act):
        graph.add_node(node)
    graph.add_edge(START, "triage")
    graph.add_edge("triage", "gather")
    graph.add_conditional_edges("gather", lambda state: "escalate" if state["escalate"] else "plan",
                                ["plan", "escalate"])
    graph.add_edge("plan", "check")
    graph.add_conditional_edges("check", after_check, ["act", "plan", "escalate"])
    graph.add_edge("escalate", "act")
    graph.add_edge("act", END)
    return graph.compile(checkpointer=checkpointer)
