"""
Travel Planning — Peer-to-peer handoff between specialists

Pattern: Flight and Hotel specialists hand off directly to each
other (no central hub). Each owns domain-specific tools and can
invoke the other when the conversation shifts.

  Flight ◄──► Hotel
"""

import asyncio

from dotenv import find_dotenv, load_dotenv

_ = load_dotenv(find_dotenv())  # read local .env file

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver

from langgraph_swarm import create_handoff_tool, create_swarm

model = ChatOpenAI(model="gpt-5.4-nano")

# ── Domain tools ─────────────────────────────────────────────────

FLIGHTS_DB = {
    "NYC-LON-001": {"route": "New York → London", "price": "$450", "date": "2025-08-15"},
    "NYC-LON-002": {"route": "New York → London", "price": "$520", "date": "2025-08-16"},
    "LON-PAR-001": {"route": "London → Paris", "price": "$120", "date": "2025-08-20"},
}

HOTELS_DB = {
    "LON-H1": {"name": "The Grand London", "price": "$180/night", "rating": "4.5★"},
    "LON-H2": {"name": "Budget Inn London", "price": "$75/night", "rating": "3.8★"},
    "PAR-H1": {"name": "Parisian Palace", "price": "$220/night", "rating": "4.7★"},
}


@tool
def search_flights(origin: str, destination: str) -> str:
    """Search available flights between two cities."""
    results = [
        f"  {fid}: {info['route']} on {info['date']} — {info['price']}"
        for fid, info in FLIGHTS_DB.items()
        if origin.lower() in info["route"].lower()
        and destination.lower() in info["route"].lower()
    ]
    return "\n".join(results) if results else "No flights found for that route."


@tool
def search_hotels(city: str) -> str:
    """Search available hotels in a city."""
    results = [
        f"  {hid}: {info['name']} — {info['price']} ({info['rating']})"
        for hid, info in HOTELS_DB.items()
        if city.lower() in hid.lower() or city.lower() in info["name"].lower()
    ]
    return "\n".join(results) if results else "No hotels found in that city."


# ── Handoff tools ────────────────────────────────────────────────

transfer_to_hotel = create_handoff_tool(
    agent_name="hotel_specialist",
    description="Transfer to Hotel specialist for accommodation questions.",
)
transfer_to_flight = create_handoff_tool(
    agent_name="flight_specialist",
    description="Transfer to Flight specialist for flight booking questions.",
)

# ── Agents ───────────────────────────────────────────────────────

flight_specialist = create_agent(
    model,
    tools=[search_flights, transfer_to_hotel],
    system_prompt=(
        "You are a Flight specialist. Help users find and compare flights. "
        "Use the search_flights tool to look up options. "
        "If the user asks about hotels or accommodation, transfer to the Hotel specialist."
    ),
    name="flight_specialist",
)

hotel_specialist = create_agent(
    model,
    tools=[search_hotels, transfer_to_flight],
    system_prompt=(
        "You are a Hotel specialist. Help users find accommodation. "
        "Use the search_hotels tool to look up options. "
        "If the user asks about flights, transfer to the Flight specialist."
    ),
    name="hotel_specialist",
)

# ── Swarm ────────────────────────────────────────────────────────

workflow = create_swarm(
    [flight_specialist, hotel_specialist],
    default_active_agent="flight_specialist",
)
app = workflow.compile(checkpointer=MemorySaver())


# ── Streaming helper ─────────────────────────────────────────────


async def stream_conversation(messages: list[dict], config: dict) -> None:
    async for chunk in app.astream(
        {"messages": messages},
        config,
        stream_mode="updates",
        subgraphs=True,
    ):
        if isinstance(chunk, tuple) and len(chunk) == 2:
            namespace, data = chunk
            subgraph_name = (
                namespace[-1].split(":")[0] if namespace and ":" in namespace[-1] else (namespace[-1] if namespace else "main")
            )
            if isinstance(data, dict):
                for node_name, node_data in data.items():
                    print(f"\n{'='*60}")
                    print(f"[{subgraph_name}] Node: {node_name}")
                    print(f"{'='*60}")
                    if "messages" in node_data:
                        messages_out = node_data["messages"]
                        if not isinstance(messages_out, list):
                            messages_out = [messages_out]
                        for message in messages_out:
                            print(f"\n  {type(message).__name__}")
                            if isinstance(message, AIMessage):
                                if message.content:
                                    print(f"  {message.content[:500]}")
                                if message.tool_calls:
                                    print("\n  Tool Calls:")
                                    for tc in message.tool_calls:
                                        print(f"    -> {tc['name']}({tc['args']})")
                            elif isinstance(message, ToolMessage):
                                print(f"  {message.name} Result:")
                                result = str(message.content)[:300]
                                print(f"    {result}")


# ── Run ──────────────────────────────────────────────────────────


async def main():
    config = {"configurable": {"thread_id": "trip-1"}}

    print("\n>>> Turn 1: Search flights")
    await stream_conversation(
        [{"role": "user", "content": "Find me flights from New York to London."}],
        config,
    )

    print("\n\n>>> Turn 2: Ask about hotels (auto-handoff)")
    await stream_conversation(
        [{"role": "user", "content": "Great! What hotels are available in London?"}],
        config,
    )


if __name__ == "__main__":
    asyncio.run(main())
