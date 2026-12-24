"""
Content Pipeline — Sequential Researcher → Writer → Editor chain

Pattern: A linear pipeline where each agent does its job and
hands off to the next. The Researcher gathers info, the Writer
drafts content, and the Editor polishes it.

  Researcher ──► Writer ──► Editor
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

KNOWLEDGE_BASE = {
    "solar energy": (
        "Solar energy is radiant light and heat from the Sun. "
        "Photovoltaic cells convert sunlight directly into electricity. "
        "Global solar capacity reached 1,185 GW in 2023. "
        "Solar is now the cheapest source of electricity in many regions."
    ),
    "electric vehicles": (
        "Electric vehicles (EVs) use electric motors powered by batteries. "
        "Global EV sales exceeded 14 million units in 2023. "
        "Battery costs have fallen 90% since 2010. "
        "Major automakers plan to phase out ICE vehicles by 2035."
    ),
}


@tool
def research_topic(topic: str) -> str:
    """Look up information about a topic from the knowledge base."""
    for key, info in KNOWLEDGE_BASE.items():
        if key in topic.lower():
            return f"Research findings on '{key}':\n{info}"
    return f"No information found for '{topic}'. Please use your general knowledge."


# ── Handoff tools (one-directional pipeline) ─────────────────────

transfer_to_writer = create_handoff_tool(
    agent_name="writer_agent",
    description="Hand off research findings to the Writer to draft the article.",
)
transfer_to_editor = create_handoff_tool(
    agent_name="editor_agent",
    description="Hand off the draft article to the Editor for final polishing.",
)

# ── Agents ───────────────────────────────────────────────────────

researcher_agent = create_agent(
    model,
    tools=[research_topic, transfer_to_writer],
    system_prompt=(
        "You are a Researcher. When given a topic:\n"
        "1. Use the research_topic tool to gather information.\n"
        "2. Summarize your findings clearly.\n"
        "3. Transfer to the Writer with your research summary.\n\n"
        "Always research first, then hand off."
    ),
    name="researcher_agent",
)

writer_agent = create_agent(
    model,
    tools=[transfer_to_editor],
    system_prompt=(
        "You are a Writer. Based on the research provided in the conversation:\n"
        "1. Write a short, engaging blog post (3-4 paragraphs).\n"
        "2. Include a catchy title.\n"
        "3. Transfer the draft to the Editor.\n\n"
        "Do NOT research — use only the information already provided."
    ),
    name="writer_agent",
)

editor_agent = create_agent(
    model,
    tools=[],  # Editor is the final stage — no handoffs
    system_prompt=(
        "You are an Editor. Review the draft article and:\n"
        "1. Fix any grammar or style issues.\n"
        "2. Improve clarity and flow.\n"
        "3. Present the final polished version.\n\n"
        "Output the final article directly."
    ),
    name="editor_agent",
)

# ── Swarm ────────────────────────────────────────────────────────

workflow = create_swarm(
    [researcher_agent, writer_agent, editor_agent],
    default_active_agent="researcher_agent",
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
    config = {"configurable": {"thread_id": "article-1"}}

    print("\n>>> Content Pipeline: Research → Write → Edit")
    await stream_conversation(
        [{"role": "user", "content": "Write me a blog post about solar energy."}],
        config,
    )


if __name__ == "__main__":
    asyncio.run(main())
