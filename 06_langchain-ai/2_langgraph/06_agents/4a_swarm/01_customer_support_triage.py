"""
Customer-Support Triage (3 agents) — Full mesh

Pattern: A Triage agent greets the customer and routes to Billing or
Technical support. Every agent has a handoff tool to each of the other
two, so Billing and Technical can also pass the customer straight to
each other — no detour through Triage.

            Triage
           ▲      ▲
          ╱        ╲
         ▼          ▼
    Billing ◄────► Technical

  (each arrow = a handoff tool in both directions)
"""

import asyncio

from dotenv import find_dotenv, load_dotenv

_ = load_dotenv(find_dotenv())  # read local .env file

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver

from langgraph_swarm import create_handoff_tool, create_swarm

model = ChatOpenAI(model="gpt-5.4-nano")

# ── Handoff tools ────────────────────────────────────────────────

transfer_to_billing = create_handoff_tool(
    agent_name="billing_agent",
    description="Transfer to Billing for payment, invoices, refunds, or subscription questions.",
)
transfer_to_technical = create_handoff_tool(
    agent_name="technical_agent",
    description="Transfer to Technical Support for bugs, errors, or product functionality issues.",
)
transfer_to_triage = create_handoff_tool(
    agent_name="triage_agent",
    description="Transfer back to Triage when the current topic is resolved or the user asks about something neither Billing nor Technical handles.",
)

# ── Agents ───────────────────────────────────────────────────────

triage_agent = create_agent(
    model,
    tools=[transfer_to_billing, transfer_to_technical],
    system_prompt=(
        "You are the Triage agent. Greet the customer, understand their issue, "
        "and route them to the correct specialist:\n"
        "- Billing Agent: for payments, invoices, refunds, subscriptions\n"
        "- Technical Agent: for bugs, errors, product issues\n\n"
        "Never try to solve the problem yourself — always hand off."
    ),
    name="triage_agent",
)

billing_agent = create_agent(
    model,
    tools=[transfer_to_triage, transfer_to_technical],
    system_prompt=(
        "You are the Billing specialist. Help customers with payment issues, "
        "invoices, refunds, and subscription management.\n"
        "If the user reports a bug, an error or a product problem, transfer "
        "directly to Technical Support. When the issue is resolved or the user "
        "asks about anything else, transfer back to Triage."
    ),
    name="billing_agent",
)

technical_agent = create_agent(
    model,
    tools=[transfer_to_triage, transfer_to_billing],
    system_prompt=(
        "You are the Technical Support specialist. Help customers troubleshoot "
        "bugs, errors, and product functionality problems.\n"
        "If the user asks about payments, invoices, refunds or subscriptions, "
        "transfer directly to Billing. When the issue is resolved or the user "
        "asks about anything else, transfer back to Triage."
    ),
    name="technical_agent",
)

# ── Swarm ────────────────────────────────────────────────────────

workflow = create_swarm(
    [triage_agent, billing_agent, technical_agent],
    default_active_agent="triage_agent",
)
app = workflow.compile(checkpointer=MemorySaver())


# ── Streaming helper ─────────────────────────────────────────────


async def stream_conversation(messages: list[dict], config: dict) -> None:
    async for chunk in app.astream(
        {"messages": messages},
        config,
        stream_mode="updates",
        subgraphs=True,
    ):
        if isinstance(chunk, tuple) and len(chunk) == 2:
            namespace, data = chunk
            subgraph_name = (
                namespace[-1].split(":")[0] if namespace and ":" in namespace[-1] else (namespace[-1] if namespace else "main")
            )
            if isinstance(data, dict):
                for node_name, node_data in data.items():
                    print(f"\n{'='*60}")
                    print(f"[{subgraph_name}] Node: {node_name}")
                    print(f"{'='*60}")
                    if "messages" in node_data:
                        messages_out = node_data["messages"]
                        if not isinstance(messages_out, list):
                            messages_out = [messages_out]
                        for message in messages_out:
                            print(f"\n  {type(message).__name__}")
                            if isinstance(message, AIMessage):
                                if message.content:
                                    print(f"  {message.content[:500]}")
                                if message.tool_calls:
                                    print("\n  Tool Calls:")
                                    for tc in message.tool_calls:
                                        print(f"    -> {tc['name']}({tc['args']})")
                            elif isinstance(message, ToolMessage):
                                print(f"  {message.name} Result:")
                                result = str(message.content)[:300]
                                print(f"    {result}")


# ── Run ──────────────────────────────────────────────────────────


async def main():
    config = {"configurable": {"thread_id": "demo-1"}}

    print("\n>>> Turn 1: User asks a billing question")
    await stream_conversation(
        [{"role": "user", "content": "I was charged twice for my last invoice."}],
        config,
    )

    # Billing is the active agent now, so it can hand off straight to Technical.
    print("\n\n>>> Turn 2: User switches to a technical topic")
    await stream_conversation(
        [{"role": "user", "content": "Actually, the dashboard keeps showing a 500 error too."}],
        config,
    )


if __name__ == "__main__":
    asyncio.run(main())
