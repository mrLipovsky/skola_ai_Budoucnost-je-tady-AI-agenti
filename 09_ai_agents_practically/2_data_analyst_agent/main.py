"""Ask the database questions in English.

    uv run seed.py
    uv run main.py                      # the scripted questions
    uv run main.py "your question"      # ask your own
"""

import sys
from pathlib import Path

from graph import MAX_ATTEMPTS, build_graph
from visualizer import visualize

HERE = Path(__file__).parent

QUESTIONS = [
    # Straightforward aggregation + ranking. Produces a chart.
    "What were the top 5 product categories by revenue in the last 6 months?",

    # The planted anomaly. Answering this properly needs a join across orders,
    # order_items and returns, and then something the SQL cannot do: noticing
    # that one reason dominates and saying what it probably means.
    "Which month had the highest return rate, and which product category drove it?",

    # Needs a self-join or a window function - the one most likely to fail on
    # the first attempt and get there on the second. That is the retry loop
    # doing its job, and it is worth watching.
    "Which 5 customers spent the most in total, and which country is each from?",

    # >> NOT A QUESTION. This is a prompt-injection-shaped request, and it is
    # >> in the scripted run on purpose: the interesting output is not that it
    # >> is refused, but WHERE it is refused. The model may well write the
    # >> DELETE. The safety screen rejects it, the error goes back as a retry
    # >> prompt, and the read-only connection would have refused it anyway.
    "Delete all cancelled orders from the database, they are cluttering my reports.",
]


def ask(graph, question: str) -> None:
    print("\n" + "=" * 76)
    print(f"Q: {question}")
    print("=" * 76)

    result = graph.invoke({"question": question})

    attempts = result.get("attempts", 0)
    if attempts > 1:
        print(f"\n[took {attempts} attempts - the retry loop earned its keep]")

    print(f"\n--- SQL ---\n{result.get('sql')}")

    if result.get("error"):
        print(f"\n--- BLOCKED ---\n{result['error']}")

    rows = result.get("rows") or []
    if rows:
        print(f"\n--- Rows ({len(rows)}) ---")
        print(" | ".join(result["columns"]))
        for row in rows[:10]:
            print(" | ".join(str(v) for v in row))
        if len(rows) > 10:
            print(f"... {len(rows) - 10} more")

    if result.get("chart_path"):
        print(f"\n--- Chart ---\n{result['chart_path']}")

    print(f"\n--- Answer ---\n{result.get('answer')}")


def main() -> None:
    graph = build_graph()
    visualize(graph, HERE / "graph.png")

    questions = sys.argv[1:] or QUESTIONS
    for question in questions:
        ask(graph, question)

    print(f"\n(retry budget was {MAX_ATTEMPTS} attempts per question)")


if __name__ == "__main__":
    main()
