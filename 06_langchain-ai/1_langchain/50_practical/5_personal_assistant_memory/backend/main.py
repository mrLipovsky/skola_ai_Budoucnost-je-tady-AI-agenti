"""The personal assistant in the terminal - the agent is in agent.py, the memory manager in memory.py.

    uv run main.py --demo   # Jana in 3 chats, then Petr - a scripted conversation
    uv run main.py          # chat yourself: /new = a new chat, /user petr, /memory

Everything is in RAM here (InMemorySaver + InMemoryStore): stop the script and
it forgets. The web server (server.py) runs the same agent on SQLite or Postgres.
"""

import asyncio
import sys

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from agent import Context, build_agent
from memory import saved_facts, update_memory

# (user, chat, message). Chat 2 and chat 3 start EMPTY - only the facts carry over.
DEMO = [
    ("jana", "1", "Hi! I live in Brno and I have a dog called Rex."),
    ("jana", "1", "He is a beagle. And I drive a Skoda Octavia."),
    ("jana", "2", "What is the name of my dog?"),
    ("jana", "2", "I sold the Octavia. I have a new car now, a Subaru Impreza!"),
    ("jana", "3", "Which car do I drive?"),
    ("petr", "1", "What is the name of my dog?"),
]

store = InMemoryStore()
agent = build_agent(InMemorySaver(), store)


async def turn(user_id: str, chat_id: str, text: str) -> None:
    # one chat = one thread. A thread_id is global, so it names the user too.
    config = {"configurable": {"thread_id": f"{user_id}/{chat_id}"}}

    # the memory manager reads the assistant's last message, to understand "he" or "yes"
    state = await agent.aget_state(config)
    messages = state.values.get("messages", [])
    last_reply = next((m.text for m in reversed(messages) if isinstance(m, AIMessage)), "")

    # 1. short-term: send ONLY the new message - the checkpointer adds the chat so far
    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": text}]},
        config=config,
        context=Context(user_id=user_id, name=user_id.title()),
    )
    print(f"PAL: {result['messages'][-1].text}")

    # 2. long-term: did the message tell us something worth keeping?
    for change in await update_memory(store, user_id, chat_id, text, last_reply):
        was = f"   (was: {change['old']})" if "old" in change else ""
        print(f"  [memory {change['action']}] {change['fact']}{was}")


async def show_memory(user_id: str) -> None:
    items = await saved_facts(store, user_id)
    print(f"\nLong-term memory of {user_id} - namespace ('memories', '{user_id}'):")
    for item in items:
        print(f"  - {item.value['fact']}   (chat {item.value['chat_id']})")
    if not items:
        print("  - nothing")


async def demo() -> None:
    current = None
    for user_id, chat_id, text in DEMO:
        if (user_id, chat_id) != current:
            current = (user_id, chat_id)
            print(f"\n=== {user_id} · chat {chat_id} · thread_id '{user_id}/{chat_id}' ===")
        print(f"\nYOU: {text}")
        await turn(user_id, chat_id, text)
    await show_memory("jana")
    await show_memory("petr")


async def chat() -> None:
    user_id, chat_id = "jana", 1
    print("Commands: /new (a new chat), /user <name>, /memory. An empty line stops.")
    while True:
        text = input(f"\n[{user_id} · chat {chat_id}] YOU: ").strip()
        if text in ("", "exit", "quit"):
            break
        if text == "/new":
            chat_id += 1
        elif text.startswith("/user "):
            user_id, chat_id = text.split()[1].lower(), 1
        elif text == "/memory":
            await show_memory(user_id)
        else:
            await turn(user_id, str(chat_id), text)


if __name__ == "__main__":
    asyncio.run(demo() if "--demo" in sys.argv else chat())
