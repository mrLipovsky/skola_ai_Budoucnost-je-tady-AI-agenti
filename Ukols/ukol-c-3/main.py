import os

from agents import Agent, Runner
from dotenv import load_dotenv

from tools import calculate, get_product, list_products, search_products

load_dotenv()

if not os.getenv("OPENAI_API_KEY"):
    raise RuntimeError("Missing OPENAI_API_KEY. Copy .env.example to .env and add your key.")

agent = Agent(
    name="Product Assistant",
    instructions=(
        "You are a helpful product assistant. "
        "Use the available tools whenever the user asks about products, prices, stock, "
        "or calculations. Never invent database values. Answer clearly and concisely."
    ),
    tools=[search_products, get_product, list_products, calculate],
)


def main() -> None:
    print("AI Product Agent (type 'exit' to quit)")
    print("-" * 45)

    while True:
        question = input("\nYou: ").strip()
        if question.lower() in {"exit", "quit"}:
            break
        if not question:
            continue

        result = Runner.run_sync(agent, question)
        print(f"\nAgent: {result.final_output}")


if __name__ == "__main__":
    main()
