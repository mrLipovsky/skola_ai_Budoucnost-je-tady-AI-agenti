"""Commission a research brief.

    uv run main.py
    uv run main.py "your research topic"

Progress is streamed. A research run takes minutes, and a process that prints
nothing for four minutes is indistinguishable from a hung one - which is the
most common reason people kill a working agent.
"""

import sys
import time
from pathlib import Path

from graph import MAX_ROUNDS, build_graph
from visualizer import visualize

HERE = Path(__file__).parent

DEFAULT_TOPIC = (
    "Competitive landscape for open-source AI agent frameworks in 2026: "
    "which frameworks have real adoption, what each is best at, and where "
    "LangGraph sits among them."
)


def run(topic: str) -> None:
    graph = build_graph()
    visualize(graph, HERE / "graph.png")

    print("=" * 76)
    print("BRIEF")
    print("=" * 76)
    print(topic)
    print()

    started = time.monotonic()
    final: dict = {}

    # stream_mode="updates" yields {node_name: what_that_node_returned} as each
    # node finishes. That is what makes a parallel fan-out legible - you see
    # three researchers land one at a time rather than one long silence.
    for chunk in graph.stream({"topic": topic}, stream_mode="updates"):
        for node, update in chunk.items():
            elapsed = time.monotonic() - started

            if node == "plan":
                print(f"[{elapsed:6.1f}s] plan:")
                for question in update["plan"]:
                    print(f"           - {question}")

            elif node == "researcher":
                for finding in update["findings"]:
                    head = finding["summary"].splitlines()[0][:70] if finding["summary"] else ""
                    print(f"[{elapsed:6.1f}s] researcher done: {finding['question'][:56]}")
                    print(f"           -> {head}...")

            elif node == "critic":
                if update.get("gaps"):
                    print(f"[{elapsed:6.1f}s] critic: not satisfied, {len(update['gaps'])} gap(s)")
                    for gap in update["gaps"]:
                        print(f"           ? {gap}")
                else:
                    print(f"[{elapsed:6.1f}s] critic: satisfied")

            elif node == "writer":
                print(f"[{elapsed:6.1f}s] writer: brief written")
                final = update

    print("\n" + "=" * 76)
    print("BRIEF")
    print("=" * 76)
    print(final.get("brief", "(no brief produced)"))
    print(f"\nSaved to {HERE / 'output' / 'brief.md'}")
    print(f"(research budget was {MAX_ROUNDS} rounds)")


if __name__ == "__main__":
    run(" ".join(sys.argv[1:]) or DEFAULT_TOPIC)
