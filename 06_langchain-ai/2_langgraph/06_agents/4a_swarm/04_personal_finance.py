"""
Personal Finance — Domain-specialist pair (Budget ↔ Investment)

Pattern: Two peer specialists that freely hand off to each other.
Each has its own domain tools. The Budget advisor handles expense
tracking and the Investment advisor handles portfolio questions.

  Budget ◄──► Investment
"""

import asyncio

from dotenv import find_dotenv, load_dotenv

_ = load_dotenv(find_dotenv())  # read local .env file

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver

from langgraph_swarm import create_handoff_tool, create_swarm

model = ChatOpenAI(model="gpt-5.4-nano")

# ── Domain tools ─────────────────────────────────────────────────

MONTHLY_EXPENSES = {
    "rent": 1500,
    "groceries": 400,
    "utilities": 150,
    "transport": 120,
    "entertainment": 200,
    "subscriptions": 60,
}

PORTFOLIO = {
    "AAPL": {"shares": 10, "avg_price": 150.0, "current_price": 195.0},
    "GOOGL": {"shares": 5, "avg_price": 120.0, "current_price": 175.0},
    "VTI": {"shares": 20, "avg_price": 200.0, "current_price": 240.0},
}


@tool
def get_expense_breakdown() -> str:
    """Get the user's monthly expense breakdown."""
    total = sum(MONTHLY_EXPENSES.values())
    lines = [f"  {cat}: ${amt}" for cat, amt in MONTHLY_EXPENSES.items()]
    lines.append(f"  ---\n  Total: ${total}")
    return "Monthly expenses:\n" + "\n".join(lines)


@tool
def calculate_savings(monthly_income: float) -> str:
    """Calculate monthly savings given an income."""
    total_expenses = sum(MONTHLY_EXPENSES.values())
    savings = monthly_income - total_expenses
    rate = (savings / monthly_income * 100) if monthly_income > 0 else 0
    return (
        f"Income: ${monthly_income:.0f}\n"
        f"Expenses: ${total_expenses}\n"
        f"Savings: ${savings:.0f} ({rate:.1f}% savings rate)"
    )


@tool
def get_portfolio_summary() -> str:
    """Get the user's investment portfolio summary."""
    lines = []
    total_value = 0.0
    total_gain = 0.0
    for ticker, info in PORTFOLIO.items():
        value = info["shares"] * info["current_price"]
        cost = info["shares"] * info["avg_price"]
        gain = value - cost
        total_value += value
        total_gain += gain
        lines.append(
            f"  {ticker}: {info['shares']} shares @ ${info['current_price']:.0f} "
            f"(cost ${info['avg_price']:.0f}) — P/L: ${gain:.0f}"
        )
    lines.append(f"  ---\n  Total value: ${total_value:.0f} | Total P/L: ${total_gain:.0f}")
    return "Portfolio:\n" + "\n".join(lines)


@tool
def calculate_allocation() -> str:
    """Calculate portfolio allocation percentages."""
    total = sum(info["shares"] * info["current_price"] for info in PORTFOLIO.values())
    lines = []
    for ticker, info in PORTFOLIO.items():
        value = info["shares"] * info["current_price"]
        pct = (value / total * 100) if total > 0 else 0
        lines.append(f"  {ticker}: {pct:.1f}%")
    return "Portfolio allocation:\n" + "\n".join(lines)


# ── Handoff tools ────────────────────────────────────────────────

transfer_to_investment = create_handoff_tool(
    agent_name="investment_advisor",
    description="Transfer to Investment Advisor for portfolio, stocks, and investment questions.",
)
transfer_to_budget = create_handoff_tool(
    agent_name="budget_advisor",
    description="Transfer to Budget Advisor for expense tracking, savings, and budgeting questions.",
)

# ── Agents ───────────────────────────────────────────────────────

budget_advisor = create_agent(
    model,
    tools=[get_expense_breakdown, calculate_savings, transfer_to_investment],
    system_prompt=(
        "You are a Budget Advisor. Help users understand their spending, "
        "track expenses, and maximize savings.\n"
        "If the user asks about investments or portfolio, transfer to the Investment Advisor."
    ),
    name="budget_advisor",
)

investment_advisor = create_agent(
    model,
    tools=[get_portfolio_summary, calculate_allocation, transfer_to_budget],
    system_prompt=(
        "You are an Investment Advisor. Help users understand their portfolio, "
        "asset allocation, and investment strategy.\n"
        "If the user asks about budgeting, expenses, or savings, transfer to the Budget Advisor."
    ),
    name="investment_advisor",
)

# ── Swarm ────────────────────────────────────────────────────────

workflow = create_swarm(
    [budget_advisor, investment_advisor],
    default_active_agent="budget_advisor",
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
    config = {"configurable": {"thread_id": "finance-1"}}

    print("\n>>> Turn 1: Ask about expenses")
    await stream_conversation(
        [{"role": "user", "content": "Show me my monthly expenses."}],
        config,
    )

    print("\n\n>>> Turn 2: Ask about portfolio (auto-handoff)")
    await stream_conversation(
        [{"role": "user", "content": "How is my investment portfolio doing?"}],
        config,
    )

    print("\n\n>>> Turn 3: Cross-domain question")
    await stream_conversation(
        [{"role": "user", "content": "Given my savings, how much more could I invest each month if my income is $5000?"}],
        config,
    )


if __name__ == "__main__":
    asyncio.run(main())
