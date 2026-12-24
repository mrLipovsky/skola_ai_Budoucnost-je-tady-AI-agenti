"""Insurance - first notice of loss (FNOL) for car claims, as a LangGraph graph.

A policyholder reports a claim in their own words. The graph:

               ┌─ check_policy ──┐
    extract ───┼─ check_history ─┼─ triage ─┬─ fast_track ─┬─ settle ─ write_letter
               └─ assess_damage ─┘          └─ adjuster ───┘
                                               (interrupt: a person decides)

- extract, assess_damage, write_letter: the model reads and writes text
- check_policy, check_history, triage, settle: plain code decides (rules.py)
- the three checks run IN PARALLEL; triage waits for all three
- a small, clean, covered claim is paid at once - every other claim waits
  for an adjuster, with the model's facts and the code's recommendation

One graph, two doors: main.py (the terminal) and server.py (the web UI).
Only the checkpointer differs.
"""

import os
from typing import Literal, TypedDict

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field

import claims
import rules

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
    timeout=120,  # a dropped connection must fail, not hang for the default 10 minutes
    max_retries=1,
)


# --- what the model must return: data, not prose ----------------------------


class ClaimFacts(BaseModel):
    """The facts of a car claim, taken from the policyholder's own words."""

    loss_date: str = Field(description="The day of the loss, as YYYY-MM-DD. For a night, the first day.")
    peril: Literal["collision", "glass", "theft", "vandalism", "hail", "fire", "other"] = Field(
        description="collision = the car hit or was hit by something; glass = only a window or the "
                    "windscreen broke (a stone chip, a crack); theft = the car or parts were stolen; "
                    "vandalism = someone damaged it on purpose; hail, fire = the weather or a fire")
    place: str = Field(description="Where it happened")
    third_party: bool = Field(description="True if another vehicle or person caused it")
    police_report: bool = Field(description="True only if the text gives a police case number or report")
    estimated_eur: float = Field(description="The amount the policyholder names, in EUR. 0 if none.")
    summary: str = Field(description="One sentence: what happened")


class DamageCheck(BaseModel):
    """Does the damage fit the story?"""

    consistent: bool = Field(description="True if the described damage fits how it happened")
    severity: Literal["minor", "moderate", "severe"]
    questions: list[str] = Field(description="At most 2 questions an adjuster should ask. Empty if none.")


# function calling: on this model it gave the right types every time (json_schema did not)
extractor = llm.with_structured_output(ClaimFacts, method="function_calling")
damage_checker = llm.with_structured_output(DamageCheck, method="function_calling")


class ClaimState(TypedDict, total=False):
    claim_id: str
    policy_id: str
    text: str  # the policyholder's words
    facts: dict  # ClaimFacts
    policy: dict  # check_policy: covered? how much?
    history: dict  # check_history: fraud signals
    damage: dict  # DamageCheck
    route: str  # fast_track | adjuster
    signals: list[str]
    recommendation: dict  # what the code recommends: approve / reject, and the amount
    decision: dict  # what was decided, and by whom
    letter: str  # the letter to the policyholder


# --- the nodes ----------------------------------------------------------------


def extract(state: ClaimState) -> dict:
    facts = extractor.invoke([
        ("system", "You read car insurance claims. Take the facts from the policyholder's text. "
                   "Do not guess: a fact that is not in the text is false, 0 or 'other'."),
        ("user", state["text"]),
    ])
    claims.update(state["claim_id"], loss_date=facts.loss_date, status="checking")
    return {"facts": facts.model_dump()}


def check_policy(state: ClaimState) -> dict:
    return {"policy": rules.check_policy(state["policy_id"], state["facts"])}


def check_history(state: ClaimState) -> dict:
    return {"history": rules.check_history(state["claim_id"], state["policy_id"], state["facts"])}


def assess_damage(state: ClaimState) -> dict:
    check = damage_checker.invoke([
        ("system", "You are a motor claims assessor. Compare the damage with how it happened. "
                   "A fact you cannot check is not a problem."),
        ("user", state["text"]),
    ])
    return {"damage": check.model_dump()}


def triage(state: ClaimState) -> dict:
    return rules.triage(state["policy"], state["history"], state["damage"], state["facts"])


def fast_track(state: ClaimState) -> dict:
    return {"decision": {**state["recommendation"], "by": "fast track (rules)", "note": ""}}


def adjuster(state: ClaimState) -> dict:
    claims.update(state["claim_id"], status="waiting for adjuster")
    # the run stops HERE and is saved in the checkpointer; Command(resume=...) brings the answer
    answer = interrupt({
        "claim_id": state["claim_id"],
        "recommendation": state["recommendation"],
        "signals": state["signals"],
        "question": "Approve (you may change the amount) or reject?",
    })
    return {"decision": {"action": answer["action"], "payout_eur": answer.get("payout_eur") or 0,
                         "reason": answer.get("note") or state["recommendation"]["reason"],
                         "by": "adjuster", "note": answer.get("note", "")}}


def settle(state: ClaimState) -> dict:
    decision = state["decision"]
    payout = decision["payout_eur"] if decision["action"] == "approve" else 0
    claims.update(state["claim_id"], status="approved" if decision["action"] == "approve" else "rejected",
                  payout_eur=payout)
    return {}


def write_letter(state: ClaimState) -> dict:
    decision, facts, policy = state["decision"], state["facts"], state["policy"]
    outcome = (f"APPROVED. We pay {decision['payout_eur']:.2f} EUR. The deductible of "
               f"{policy.get('deductible_eur', 0)} EUR is already taken off." if decision["action"] == "approve"
               else "REJECTED. We pay nothing.")
    reply = llm.invoke([
        ("system", "You write short letters for Elbe Mutual, a car insurer. At most 90 words. "
                   "Use exactly the decision and the amount given - never change or add a number. "
                   "Start with 'Dear', end with 'Elbe Mutual claims team'. Only the letter, no notes."),
        ("user", f"Policyholder: {policy.get('holder', 'customer')}\nClaim: {state['claim_id']}\n"
                 f"What happened: {facts['summary']}\nDecision: {outcome}\nReason: {decision['reason']}"),
    ])
    return {"letter": reply.text.strip()}


def after_triage(state: ClaimState) -> Literal["fast_track", "adjuster"]:
    return state["route"]


def build_graph(checkpointer):
    graph = StateGraph(ClaimState)
    for node in (extract, check_policy, check_history, assess_damage, triage,
                 fast_track, adjuster, settle, write_letter):
        graph.add_node(node)
    graph.add_edge(START, "extract")
    for check in ("check_policy", "check_history", "assess_damage"):
        graph.add_edge("extract", check)  # fan out: the three checks run at the same time
    graph.add_edge(["check_policy", "check_history", "assess_damage"], "triage")  # fan in: wait for all
    graph.add_conditional_edges("triage", after_triage)
    graph.add_edge("fast_track", "settle")
    graph.add_edge("adjuster", "settle")
    graph.add_edge("settle", "write_letter")
    graph.add_edge("write_letter", END)
    return graph.compile(checkpointer=checkpointer)
