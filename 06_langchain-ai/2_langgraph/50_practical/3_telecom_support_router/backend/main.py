"""The support desk in the terminal: you are the logged-in customer.

    uv run main.py --demo            # Jana (C-1001): bill, credit, no data, plan, a person
    uv run main.py C-1003            # chat yourself as Eva - her data stopped yesterday
    uv run main.py C-1002            # chat yourself as Pavel - he pays for more than he uses

The CRM is a SQLite file (crm.sqlite), emptied at the start. The chat uses
InMemorySaver: it lives as long as this process. server.py keeps it in a database.

A hand-over to a person stops the run (interrupt). Here you are the colleague
too: type the answer after STAFF:, and end it with /close to give the chat
back to the router. In --demo a fixed answer closes it.
"""

import sys
import time

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

import crm
from graph import build_graph
from tools import DATA

customer_id = next((a for a in sys.argv[1:] if a.startswith("C-")), "C-1001")
demo = DATA["demo"] if "--demo" in sys.argv else None
crm.reset()
graph = build_graph(InMemorySaver())
config = {"configurable": {"thread_id": f"chat-{customer_id}", "customer_id": customer_id}}
print(f"Logged in as {DATA['customers'][customer_id]['name']} ({customer_id})\n")

DEMO_STAFF = "Hello Jana, this is Petra from Snezka Mobile. I will call you at 10:00 tomorrow about your contract. /close"


def run(payload) -> None:
    for update in graph.stream(payload, config, stream_mode="updates"):
        for node, output in update.items():
            if node == "__interrupt__":
                print(f"  .. waiting for a colleague (ticket {output[0].value['ticket']})")
                continue
            if node == "router":
                print(f"  -> router: {output['department']} ({output['reason']})")
                continue
            if node == "check" and output.get("retry"):
                print("  !! check: the reply promised a credit that the CRM does not have - taken back, try again")
            for message in output.get("messages", []):
                if isinstance(message, AIMessage) and message.tool_calls:
                    for call in message.tool_calls:
                        print(f"  -> {node}.{call['name']}({call['args']})")
                elif isinstance(message, ToolMessage):
                    print(f"  <- {message.text[:110]}")
                elif isinstance(message, AIMessage):
                    print(f"{(message.name or node).upper()}: {message.text}\n")


start = time.time()
for text in demo or iter(lambda: input("YOU: ").strip(), ""):
    if demo:
        print(f"YOU: {text}")
    run({"messages": [("user", text)]})
    while graph.get_state(config).interrupts:  # a person must answer before the customer goes on
        answer = DEMO_STAFF if demo else input("STAFF: ").strip()
        run(Command(resume={"text": answer.removesuffix("/close").strip(), "close": answer.endswith("/close")}))

print(f"CRM: {[(a['id'], a['kind'], a['data']) for a in crm.actions(customer_id)]}")
print(f"{time.time() - start:.1f} s")
