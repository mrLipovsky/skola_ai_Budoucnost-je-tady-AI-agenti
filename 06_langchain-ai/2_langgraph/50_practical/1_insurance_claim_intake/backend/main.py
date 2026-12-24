"""One claim through the graph, in the terminal - you are the adjuster.

    uv run main.py        # example 2: a 1,840 EUR hit-and-run - it waits for you
    uv run main.py 1      # example 1: a 640 EUR windscreen - paid at once, no person
    uv run main.py 3      # example 3: a theft 4 days after the policy started
    uv run main.py 4      # example 4: the policy had ended - even a NO goes to a person

The claims register is a SQLite file (claims.sqlite), emptied at the start.
The run uses InMemorySaver: it lives as long as this process. server.py keeps
it in a real database.
"""

import json
import sys
import time
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

import claims
import rules
from graph import build_graph

EXAMPLES = json.loads((Path(__file__).parent / "data" / "policies.json").read_text())["examples"]
START = time.time()


def show(update: dict) -> None:
    for node, output in update.items():
        if node == "__interrupt__" or not output:
            continue
        text = json.dumps(output, ensure_ascii=False)
        print(f"[{time.time() - START:5.1f}s] {node:<14} {text[:150]}{'...' if len(text) > 150 else ''}")


def ask_adjuster(request: dict) -> dict:
    rec = request["recommendation"]
    print("\n!!! A CLAIM WAITS FOR AN ADJUSTER !!!")
    print(f"recommendation: {rec['action']} {rec['payout_eur']} EUR - {rec['reason']}")
    for signal in request["signals"]:
        print(f"signal: {signal}")
    while True:
        choice = input("[a]pprove / [c]hange the amount / [r]eject ? ").strip().lower()
        if choice == "a":
            return {"action": "approve", "payout_eur": rec["payout_eur"], "note": ""}
        if choice == "c":
            amount = float(input("amount in EUR: "))
            return {"action": "approve", "payout_eur": amount, "note": input("why: ")}
        if choice == "r":
            return {"action": "reject", "payout_eur": 0, "note": input("why: ")}


def main() -> None:
    example = EXAMPLES[int(sys.argv[1]) - 1 if sys.argv[1:] else 1]
    claims.reset()  # a fresh register: else a second run finds the first one as a duplicate
    claim_id = claims.create(example["policy_id"], example["text"])
    print(f"{claim_id} · {example['policy_id']}\n{example['text']}\n")

    graph = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": claim_id}}
    payload = {"claim_id": claim_id, "policy_id": example["policy_id"], "text": example["text"]}
    while True:
        for update in graph.stream(payload, config, stream_mode="updates"):
            show(update)
        state = graph.get_state(config)
        if not state.interrupts:
            break
        answer = ask_adjuster(state.interrupts[0].value)
        while answer["action"] == "approve" and (error := rules.check_payout(example["policy_id"], answer["payout_eur"])):
            print(error)
            answer = ask_adjuster(state.interrupts[0].value)
        payload = Command(resume=answer)  # the run goes on from the adjuster node

    decision = state.values["decision"]
    print(f"\nDECISION ({decision['by']}): {decision['action']} {decision['payout_eur']} EUR")
    print(f"\nLETTER:\n{state.values['letter']}")
    print(f"\n{time.time() - START:.1f} s in total")


if __name__ == "__main__":
    main()
