"""Process the invoice inbox.

    uv run main.py        # auto-answers the review queue, so it runs unattended
    uv run main.py -i     # you work the review queue yourself
"""

import sys
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from graph import build_graph
from visualizer import visualize

HERE = Path(__file__).parent

# What the scripted run answers, per file. Chosen to show both outcomes:
# the big-but-clean invoice gets paid, the one with no PO does not.
SCRIPTED_VERDICTS = {
    "INV-2202.txt": "approve",
    "INV-2207.txt": "reject",
    "INV-2208.txt": "approve",
}

OUTCOME_MARK = {"approve": "OK  ", "review": "?   ", "reject": "STOP"}


def show_queue(payload) -> None:
    print("\n" + "-" * 76)
    print(f"REVIEW QUEUE — {len(payload['items'])} invoice(s) need a human")
    print("-" * 76)
    for item in payload["items"]:
        print(f"\n  {item['source_file']}  {item['vendor']}  {item['invoice_number']}")
        print(f"    {item['total']:,.2f} {item['currency']}")
        for reason in item["reasons"]:
            print(f"    - {reason}")
    print()


def ask_human(payload) -> dict:
    verdicts = {}
    for item in payload["items"]:
        while True:
            answer = input(f"  {item['source_file']} — approve / reject ? ").strip().lower()
            if answer.startswith("a"):
                verdicts[item["source_file"]] = "approve"
                break
            if answer.startswith("r"):
                verdicts[item["source_file"]] = "reject"
                break
    return verdicts


def main() -> None:
    interactive = "-i" in sys.argv or "--interactive" in sys.argv

    graph = build_graph(InMemorySaver())
    visualize(graph, HERE / "graph.png")

    config = {"configurable": {"thread_id": "batch-1"}}
    payload: dict | Command = {"decisions": []}

    while True:
        result = graph.invoke(payload, config=config)
        if "__interrupt__" not in result:
            break

        queue = result["__interrupt__"][0].value
        show_queue(queue)

        if interactive:
            verdicts = ask_human(queue)
        else:
            verdicts = {
                item["source_file"]: SCRIPTED_VERDICTS.get(item["source_file"], "reject")
                for item in queue["items"]
            }
            for file_name, verdict in verdicts.items():
                print(f"  [scripted] {file_name} -> {verdict}")

        payload = Command(resume=verdicts)

    print("\n" + "=" * 76)
    print("RESULT")
    print("=" * 76)
    for d in sorted(result["reviewed"], key=lambda d: d.source_file):
        inv = d.invoice
        label = f"{inv.vendor_name[:28]:28} {inv.total:>10,.2f} {inv.currency}" if inv else "unreadable"
        print(f"  [{OUTCOME_MARK[d.outcome]}] {d.source_file:14} {label}")
        for failure in d.failures:
            print(f"           ! {failure}")
        for note in d.notes:
            print(f"           - {note}")

    s = result["summary"]
    print(f"\n  {s['total']} documents -> {s['approve']} approved, {s['reject']} rejected")
    values = ", ".join(
        f"{amount:,.2f} {code}" for code, amount in s["approved_value_by_currency"].items()
    )
    print(f"  approved value: {values or '(none)'}")
    print(f"\n  written to {HERE / 'output'}/ (ledger.csv, exceptions.md, audit/, summary.json)")


if __name__ == "__main__":
    main()
