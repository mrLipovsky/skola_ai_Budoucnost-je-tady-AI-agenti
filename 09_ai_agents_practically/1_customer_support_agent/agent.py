"""The support desk itself.

The shape is deliberate, and it is not "one agent with five tools":

              ┌─────────┐
    START ──▶ │ triage  │──── critical / legal ───▶ escalate ──▶ END
              └─────────┘
                   │ everything else
                   ▼
              ┌─────────┐
              │  agent  │  RAG + order lookups + refunds (approval-gated)
              └─────────┘
                   │
                   ▼
                  END

WHY A TRIAGE STEP IN FRONT. The expensive, slow, non-deterministic part of
this system is the agent loop, and some requests must never reach it - a
report of a swelling battery is not something to be helpful about, it is
something to route to a human in one hop. Triage is one cheap structured call
that decides whether the loop runs at all. It is also where you would attach
metrics, because "what are people actually contacting us about" is a question
the business will ask on day two.

WHY THE TRIAGE RESULT IS PASSED DOWN. It is not thrown away after routing - it
is injected into the agent's context. The classifier already spent a call
working out the intent; making the agent re-derive it is pure waste.
"""

from typing import Annotated, Literal

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware, ModelCallLimitMiddleware
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from model import get_model, structured
from tools import ALL_TOOLS, REFUND_APPROVAL_THRESHOLD_USD, create_ticket

# ---------------------------------------------------------------------------
# Triage
# ---------------------------------------------------------------------------


class Triage(BaseModel):
    """How one incoming message should be handled."""

    category: Literal[
        "order_status", "returns_refunds", "technical", "billing", "safety_incident", "other"
    ] = Field(description="What the customer is contacting us about.")
    urgency: Literal["low", "normal", "high", "critical"] = Field(
        description=(
            "critical ONLY for reports of fire, smoke, swelling batteries, injury, "
            "property damage, or contact from a regulator or insurer."
        )
    )
    summary: str = Field(description="The customer's request in one sentence.")
    customer_email: str | None = Field(
        default=None, description="The customer's email address if they gave one, else null."
    )
    order_id: str | None = Field(
        default=None, description="The order id if they mentioned one, else null."
    )


class SupportState(TypedDict):
    messages: Annotated[list, add_messages]
    # A plain dict, not the Triage model. Anything you put in state gets
    # SERIALISED into the checkpoint, and a Pydantic class is not portable
    # there - LangGraph warns "Deserializing unregistered type agent.Triage
    # from checkpoint. This will be blocked in a future version." It survives
    # the in-memory checkpointer used here and would be a problem the moment
    # lesson 5 swaps in a real one. Validate with Pydantic, store plain data.
    triage: dict


def triage_node(state: SupportState) -> dict:
    """One structured call. No tools, no loop - a classifier, not an agent.

    `chat` rather than `agent`: this call never needs an agent loop, and naming
    the job is what lets the gateway serve the two differently later.

    `structured()` rather than `.with_structured_output()` - see model.py for
    the two separate reasons the obvious call does not work on a local model.
    """
    model = structured(get_model("chat"), Triage)
    last = state["messages"][-1]
    result = model.invoke(
        [
            {
                "role": "system",
                "content": (
                    "You triage incoming messages for Helix Robotics drone support. "
                    "Classify the message. Do not answer it."
                ),
            },
            {"role": "user", "content": last.content},
        ]
    )
    return {"triage": result.model_dump()}


def route_after_triage(state: SupportState) -> Literal["escalate", "support_agent"]:
    """The one decision that must not be left to the agent's judgement.

    A safety incident routed into a chatty tool loop is a bad outcome even if
    the loop eventually does the right thing, because the loop can be talked
    out of it. This branch cannot.
    """
    t = state["triage"]
    if t["urgency"] == "critical" or t["category"] == "safety_incident":
        return "escalate"
    return "support_agent"


def escalate_node(state: SupportState) -> dict:
    """Straight to a human. Deterministic - no model call at all."""
    t = state["triage"]
    ticket = create_ticket.invoke(
        {
            "email": t.get("customer_email") or "unknown@unknown",
            "subject": f"[{t['category']}] {t['summary']}",
            "body": str(state["messages"][-1].content),
            "priority": "critical",
        }
    )
    return {
        "messages": [
            AIMessage(
                content=(
                    f"I've escalated this to a Helix engineer immediately "
                    f"(ticket #{ticket['ticket_id']}). Please ground the unit and do not "
                    f"attempt another flight or a recharge. Someone will contact you directly."
                )
            )
        ]
    }


# ---------------------------------------------------------------------------
# The agent
# ---------------------------------------------------------------------------

# >> NOTE WHAT IS *NOT* IN THIS PROMPT: the $500 approval threshold.
# >>
# >> It used to be here, phrased as "refunds over $500 are held for a
# >> supervisor". The agent read that as permission to ask, and roughly half
# >> of all runs ended with "Would you like me to proceed with issuing the
# >> refund?" instead of a tool call - correct reasoning, correct arithmetic,
# >> no refund, and no approval request for anyone to act on. The same agent
# >> refunded the $420 order without hesitating, so it was the sentence about
# >> the threshold that caused it, not caution in general.
# >>
# >> Telling the agent about the guardrail made the guardrail worse. It cannot
# >> decline to call the tool AND be held at the gate - and the gate is the
# >> part that actually works. So the agent is now told only to act; the
# >> holding is done by middleware it knows nothing about.
# >>
# >> This generalises: a guardrail that needs the agent's cooperation is not a
# >> guardrail, it is a suggestion. The threshold still lives in two places
# >> that matter - the tool body, which enforces it, and the knowledge base,
# >> which lets the agent EXPLAIN it if a customer asks.
# >>
# >> A LATER ATTEMPT TO POLISH THIS PROMPT BROKE IT AGAIN, which is worth
# >> recording because it shows how narrow the margin is. After approving a
# >> refund the agent would sometimes write "I have issued a refund ... it is
# >> pending supervisor approval" - harmless-looking, mildly contradictory. The
# >> fix was one extra bullet: "never describe a completed action as still
# >> pending."
# >>
# >> Measured before: the gate fired on 3 runs out of 3. After: 0 out of 3. The
# >> agent went back to explaining the refund instead of calling the tool, so
# >> there was no approval request at all - the cosmetic bug was fixed by
# >> removing the behaviour it was cosmetic about.
# >>
# >> The word `pending` was enough. Adding it back, in a sentence explicitly
# >> telling the agent NOT to say things were pending, re-taught it that
# >> pending was a thing it could be. The bullet is gone and the wording wart
# >> stays. Prompt edits are behaviour changes: re-run the suite, and be
# >> suspicious of an edit whose only justification is tidiness.
SYSTEM_PROMPT = """\
You are a support agent for Helix Robotics, which makes the K-7 inspection drone.

How you work:
- ALWAYS call search_knowledge_base before stating any policy. Never recite a
  policy from memory - quote what the search returned.
- When a customer mentions an order, call lookup_order and use the
  `days_since_delivery` field it returns rather than working out dates yourself.
- Before refunding, confirm BOTH that the return window is still open AND that
  the reason is covered. Say which policy allows it, and deduct the restocking
  fee if one applies.
- When a refund is justified, CALL issue_refund. You act - you never offer to
  act. Do not ask the customer whether to proceed, and do not describe what you
  are about to do instead of doing it. Report the outcome after the call.
- If the knowledge base does not answer, or the customer wants something you
  are not allowed to do, call create_ticket. Guessing is worse than escalating.

Be concise and specific. Give the customer the number, the date, or the rule -
not a paragraph about how happy you are to help.
"""


def build_agent(checkpointer):
    """The inner agent: tools, guardrails, and a loop."""
    return create_agent(
        model=get_model("agent"),
        tools=ALL_TOOLS,
        system_prompt=SYSTEM_PROMPT,
        middleware=[
            # >> THE APPROVAL GATE.
            # >>
            # >> `when` is what makes this usable in the real world. Gating
            # >> EVERY refund would train whoever is on the approval queue to
            # >> click yes without reading, which is worse than no gate at all.
            # >> Gating only what actually carries risk keeps the queue small
            # >> enough that someone still looks.
            # >>
            # >> Note it reads the ARGUMENTS of the pending call - the decision
            # >> is made on the concrete $18,400, not on the tool's name.
            HumanInTheLoopMiddleware(
                interrupt_on={
                    "issue_refund": {
                        "allowed_decisions": ["approve", "edit", "reject"],
                        "description": "Refund above the support authority limit",
                        "when": lambda req: (
                            float(req.tool_call["args"].get("amount_usd") or 0)
                            > REFUND_APPROVAL_THRESHOLD_USD
                        ),
                    },
                    # Everything else runs unattended. Listing them explicitly
                    # instead of leaving them out documents the choice.
                    "create_ticket": False,
                    "search_knowledge_base": False,
                    "lookup_order": False,
                    "get_customer_orders": False,
                },
                description_prefix="APPROVAL REQUIRED",
            ),
            # A local model that gets confused can loop on the same tool until
            # something times out. This turns an unbounded hang into a bounded
            # failure - the single cheapest reliability measure available.
            ModelCallLimitMiddleware(run_limit=8, exit_behavior="end"),
        ],
        checkpointer=checkpointer,
    )


def build_graph(checkpointer):
    """Wire triage in front of the agent."""
    builder = StateGraph(SupportState)
    builder.add_node("triage", triage_node)
    builder.add_node("escalate", escalate_node)
    # The agent is a compiled graph, added as a NODE. That is what makes the
    # approval interrupt inside it surface to whoever is driving the parent -
    # the interrupt propagates out through the subgraph boundary rather than
    # having to be caught and re-raised by hand.
    builder.add_node("support_agent", build_agent(checkpointer))

    builder.add_edge(START, "triage")
    builder.add_conditional_edges("triage", route_after_triage)
    builder.add_edge("escalate", END)
    builder.add_edge("support_agent", END)

    return builder.compile(checkpointer=checkpointer)


def first_user_text(messages) -> str:
    for m in messages:
        if isinstance(m, HumanMessage):
            return str(m.content)
    return ""
