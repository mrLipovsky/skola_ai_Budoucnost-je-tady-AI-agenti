"""The exceptions desk in the terminal: no queue, no web server - just the graph.

    uv run main.py          # all 4 carrier events
    uv run main.py 4        # only the customs hold

When the graph asks for a person, you are ops: pick an option. The run uses
InMemorySaver: it lives as long as this process. worker.py keeps it in a database.
"""

import sys
import time

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

import rules
from graph import build_graph

graph = build_graph(InMemorySaver())
picked = [int(a) for a in sys.argv[1:] if a.isdigit()] or [1, 2, 3, 4]

for number in picked:
    event = rules.EXAMPLES[number - 1]
    config = {"configurable": {"thread_id": event["event_id"]}}
    print(f"\n=== {event['event_id']} {event['code']} {event['shipment_id']}: {event['text']}")
    start = time.time()
    payload = {"event": event}
    while payload is not None:
        for update in graph.stream(payload, config, stream_mode="updates"):
            for node, output in update.items():
                if node == "__interrupt__":
                    print(f"  ?? escalate: {output[0].value['why']}")
                elif node == "plan":
                    print(f"  -> plan: {output['plan']['option_id']} ({output['plan']['reason']})")
                elif node == "check":
                    problems = output["plans"][-1]["problems"]
                    print("  <- check: OK" if not problems else f"  <- check: {' '.join(problems)}")
                elif node == "act":
                    o = output["outcome"]
                    print(f"  == act ({o['by']}): {o['booked']}, {o['cost_eur']} EUR, eta {o['eta']}")
                    print(f"     to the customer: {o['customer_message']}")
        payload = None
        if graph.get_state(config).interrupts:
            ids = [o["id"] for o in rules.OPTIONS[event["shipment_id"]]]
            choice = input(f"  ops, pick one of {ids}: ").strip()
            payload = Command(resume={"option_id": choice if choice in ids else ids[0], "note": ""})
    print(f"  {time.time() - start:.1f} s")
