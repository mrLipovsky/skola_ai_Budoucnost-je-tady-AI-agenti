"""Lesson 1's support agent, wired for a server.

The AGENT is deliberately almost unchanged - same tools, same system prompt,
same approval gate. Everything that makes this a service is around it, and
that is the point worth noticing: going to production did not mean rewriting
the agent, it meant changing what it is attached to.

The three changes that are here:

  1. A checkpointer that outlives the process (passed in, see app.py).
  2. PII handling, because a public endpoint receives whatever people type.
  3. Usage tracking per thread.
"""

from langchain.agents import create_agent
from langchain.agents.middleware import (
    HumanInTheLoopMiddleware,
    ModelCallLimitMiddleware,
    PIIMiddleware,
)

from model import get_model
from observability import UsageTracker
from tools import ALL_TOOLS, REFUND_APPROVAL_THRESHOLD_USD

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

# One shared instance so /usage can read the counters the agent wrote.
usage_tracker = UsageTracker()


def build_agent(checkpointer):
    return create_agent(
        model=get_model("agent"),
        tools=ALL_TOOLS,
        system_prompt=SYSTEM_PROMPT,
        middleware=[
            # >> ORDER MATTERS: middleware composes with the first entry as the
            # >> OUTERMOST layer. PII handling goes first so that a blocked
            # >> message never reaches the model, the tools, or the checkpoint.
            #
            # >> BLOCKING CARD NUMBERS IS THE EASY HALF, and it is the right
            # >> strategy here: a customer pasting a card number into a support
            # >> chat is a problem to stop, not to quietly mask, because the
            # >> unmasked copy would otherwise be written into the checkpoint
            # >> database and sit there forever.
            PIIMiddleware("credit_card", strategy="block"),
            #
            # >> WHAT IS DELIBERATELY *NOT* HERE: email redaction on input.
            # >> `PIIMiddleware("email", strategy="redact")` is the obvious next
            # >> line and it would break this agent completely - customers
            # >> identify themselves by email, `get_customer_orders` takes an
            # >> email, and the agent would be handed `<redacted>` and be unable
            # >> to find anyone. PII rules have to be written against what the
            # >> system actually does with the data; a policy copied from
            # >> another service is how you ship an agent that cannot work.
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
                    "create_ticket": False,
                    "search_knowledge_base": False,
                    "lookup_order": False,
                    "get_customer_orders": False,
                },
                description_prefix="APPROVAL REQUIRED",
            ),
            ModelCallLimitMiddleware(run_limit=8, exit_behavior="end"),
            usage_tracker,
        ],
        checkpointer=checkpointer,
    )
