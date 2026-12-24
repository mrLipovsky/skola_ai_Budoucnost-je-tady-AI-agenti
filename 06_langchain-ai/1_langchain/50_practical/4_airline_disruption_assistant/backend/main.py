"""The disruption assistant in the terminal - the agent itself is in agent.py.

    uv run main.py          # chat with the assistant
    uv run main.py --demo   # play a scripted 3-message conversation

The web server (server.py) runs the same agent for the chat UI.
"""

import sys

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

import bookings
from agent import REJECT_MESSAGE, build_agent

DEMO = [
    "My flight MA 412 to Lisbon today was cancelled! Booking K7XQ2P. "
    "I have a meeting in Lisbon tomorrow at 9. What can you do?",
    "The one via Frankfurt is fine, book it.",
    "Do I get any money for this? If yes, please file the claim.",
]

bookings.reset()  # every terminal run starts from data/airline.json
agent = build_agent(InMemorySaver())  # memory for the chat, and for the pause


def print_step(message, seen: set) -> None:
    if message.id in seen:  # on resume the paused tool call comes back once more
        return
    seen.add(message.id)
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            print(f"  -> {call['name']}({call['args']})")
        if message.content and not message.tool_calls:
            print(f"ASSISTANT: {message.text}")
    elif isinstance(message, ToolMessage):
        print(f"  <- {message.name}: {message.content[:140]}")


def ask_passenger(request: dict) -> dict:
    args = request["args"]
    print(f"\n  >>> {request['description']}: option {args['option_id']} "
          f"for booking {args['booking_ref']}")
    answer = input("  >>> Change my ticket? [y/n] ").strip().lower()
    print()
    if answer == "y":
        return {"type": "approve"}
    return {"type": "reject", "message": REJECT_MESSAGE}


def chat_turn(payload, config, seen: set) -> None:
    while True:
        interrupt = None
        for update in agent.stream(payload, config=config, stream_mode="updates"):
            if "__interrupt__" in update:
                interrupt = update["__interrupt__"][0].value
                continue
            for node_output in update.values():
                for message in (node_output or {}).get("messages", []):
                    print_step(message, seen)
        if interrupt is None:
            return
        decisions = [ask_passenger(r) for r in interrupt["action_requests"]]
        payload = Command(resume={"decisions": decisions})


# one passenger = one thread: the chat AND a paused rebooking live here
config = {"configurable": {"thread_id": "K7XQ2P"}, "recursion_limit": 25}
seen: set = set()

messages = DEMO if "--demo" in sys.argv else None
turn = 0
while True:
    if messages is not None:
        if turn == len(messages):
            break
        text = messages[turn]
        print(f"\nYOU: {text}")
    else:
        text = input("\nYOU: ").strip()
        if text in ("", "exit", "quit"):
            break
    turn += 1
    chat_turn({"messages": [{"role": "user", "content": text}]}, config, seen)
