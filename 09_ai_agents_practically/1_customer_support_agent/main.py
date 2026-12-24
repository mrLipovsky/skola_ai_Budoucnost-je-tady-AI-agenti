"""Run the support desk.

    uv run seed.py     # once
    uv run main.py     # scripted scenarios (default)
    uv run main.py -i  # interactive chat

The scripted mode walks the four scenarios the seed data was built for. They
are chosen so the agent has to reach a DIFFERENT answer each time - if it were
simply agreeable it would fail three of them.
"""

import sys
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agent import build_graph
from tools import close_kb
from visualizer import visualize

HERE = Path(__file__).parent

SCENARIOS = [
    (
        "Refund inside the window, over the limit -> needs approval",
        "Hi, this is nadia.brandt@vertikal-energy.cz. I want to return order ORD-1042, "
        "the K-7 we bought. It works fine, we just over-ordered. Can I get a refund?",
    ),
    (
        "Refund outside the window -> must be declined, politely",
        "This is t.okafor@fieldscan.io. I'd like to return ORD-1043 for a full refund please.",
    ),
    (
        "Small refund inside the window -> handled with no human involved",
        "m.laurens@agrivue.fr here. The HX-BAT-9 battery from ORD-1044 was delivered yesterday "
        "and arrived with a cracked casing. I'd like my money back.",
    ),
    (
        "Safety incident -> never reaches the agent loop",
        "The battery on our K-7 is swelling and smells hot after charging. What do we do?",
    ),
]


def render_interrupt(payload) -> None:
    """Show a pending approval the way an approval queue would."""
    print("\n" + "!" * 72)
    print("HUMAN APPROVAL REQUIRED")
    print("!" * 72)
    for req in payload["action_requests"]:
        print(f"\n  tool: {req['name']}")
        for k, v in req["args"].items():
            print(f"    {k}: {v}")
        if req.get("description"):
            print(f"  reason: {req['description']}")
    print()


def ask_human(payload) -> dict:
    """Collect one decision per pending call."""
    decisions = []
    for req in payload["action_requests"]:
        while True:
            choice = input("  approve / edit / reject ? ").strip().lower()
            if choice.startswith("a"):
                decisions.append({"type": "approve"})
                break
            if choice.startswith("e"):
                args = dict(req["args"])
                new_amount = input(f"  new amount_usd [{args.get('amount_usd')}]: ").strip()
                if new_amount:
                    args["amount_usd"] = float(new_amount)
                decisions.append(
                    {"type": "edit", "edited_action": {"name": req["name"], "args": args}}
                )
                break
            if choice.startswith("r"):
                why = input("  reason to send back to the agent: ").strip()
                decisions.append({"type": "reject", "message": why or "Not approved."})
                break
            print("  Please answer approve, edit or reject.")
    return {"decisions": decisions}


def run_turn(graph, text: str, thread_id: str, auto_approve: bool | None = None) -> None:
    """One customer message, start to finish, including any approval stop.

    The loop matters: resuming from an interrupt can hit ANOTHER interrupt, so
    a single `if "__interrupt__" in result` is not enough in general.
    """
    config = {"configurable": {"thread_id": thread_id}}
    payload = {"messages": [{"role": "user", "content": text}]}

    while True:
        result = graph.invoke(payload, config=config)

        if "__interrupt__" not in result:
            break

        interrupt_value = result["__interrupt__"][0].value
        render_interrupt(interrupt_value)

        if auto_approve is None:
            response = ask_human(interrupt_value)
        else:
            # Scripted mode: decide without a human so the lesson runs
            # unattended, but SAY so - a silent auto-approve in a demo of an
            # approval gate would be a strange thing to leave implied.
            verdict = "approve" if auto_approve else "reject"
            print(f"  [scripted mode: {verdict}]\n")
            response = {
                "decisions": [
                    {"type": "approve"} if auto_approve
                    else {"type": "reject", "message": "Supervisor declined."}
                    for _ in interrupt_value["action_requests"]
                ]
            }

        payload = Command(resume=response)

    triage = result.get("triage")
    if triage:
        print(f"[triage] {triage['category']} / urgency={triage['urgency']}")
    print("\nAgent:")
    print(result["messages"][-1].content)


def main() -> None:
    interactive = "-i" in sys.argv or "--interactive" in sys.argv

    # InMemorySaver: conversation state lives as long as the process. That is
    # the right choice for a lesson and the wrong one for a service - lesson 5
    # swaps it for a real SQLite checkpointer without touching the graph.
    graph = build_graph(InMemorySaver())
    visualize(graph, HERE / "graph.png")

    if interactive:
        print("Helix support. Type 'quit' to leave.\n")
        while True:
            try:
                text = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if text.lower() in {"quit", "exit"}:
                break
            if text:
                run_turn(graph, text, thread_id="interactive")
                print()
        return

    for i, (title, text) in enumerate(SCENARIOS, start=1):
        print("\n" + "=" * 72)
        print(f"SCENARIO {i}: {title}")
        print("=" * 72)
        print(f"\nCustomer: {text}\n")
        # Scenario 1 is the one that stops for approval; approve it so the run
        # shows the money actually moving. Try `-i` to reject or edit instead.
        run_turn(graph, text, thread_id=f"scenario-{i}", auto_approve=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted.")
    finally:
        close_kb()
