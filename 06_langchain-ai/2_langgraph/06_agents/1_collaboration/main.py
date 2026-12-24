"""
Collaboration with three agents.

With two agents, "who is next?" has one answer: the other one. With three
agents, every agent must pick. Each agent ends its reply with
"NEXT: <teammate>", and one router function reads that line. There is still no
boss: the agents pick, the code only follows the line.

Only the reviewer can end the work, with [[[[FINAL ANSWER]]]].
"""

import os
import re
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastmcp.client.group import ClientGroup
from langchain.agents import create_agent
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning
from langchain_core.messages import AIMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict

from visualizer import visualize

load_dotenv()

# Model
llm = ChatOpenAI(model="gpt-5.4-nano")

FINAL_ANSWER = "[[[[FINAL ANSWER]]]]"

# Every agent gets the same picture of the team, so it knows whom to pick.
TEAM = (
    "You work in a team of three. All of you share one conversation.\n"
    "- researcher: searches the web (Tavily) and arXiv, reads papers, writes summaries.\n"
    "- coder: writes Python code and runs it in a code interpreter.\n"
    "- reviewer: checks the summary and the code against the user's request.\n"
    "Do only your own part. Then end your reply with exactly one line that names "
    "the teammate with the next piece of work:\n"
    "NEXT: researcher\n"
    "NEXT: coder\n"
    "NEXT: reviewer"
)

ROUTE_RULES = f"Never write {FINAL_ANSWER}. Only the reviewer ends the work."


async def get_research_mcp_tools():
    """Load tools from Tavily and arXiv MCP servers."""
    # Two servers -> ClientGroup: one MCP client per server. Every tool name
    # gets its server as a prefix (tavily_..., arxiv_...), and each tool call
    # goes to the server that owns the tool.
    servers = ClientGroup.from_config(
        {
            "mcpServers": {
                "tavily": {
                    "url": f"https://mcp.tavily.com/mcp/?tavilyApiKey={os.getenv("TAVILY_API_KEY")}",
                },
                "arxiv": {
                    "command": "uv",
                    "args": [
                        "tool",
                        "run",
                        "arxiv-mcp-server",
                        "--storage-path",
                        "/tmp/arxiv_papers",
                    ],
                    # arxiv-mcp-server speaks the older MCP protocol (mcp 1.x).
                    # Without this, the client first tries the new handshake
                    # and the server logs a long validation warning.
                    "mode": "legacy",
                },
            }
        }
    )
    mcp = MCPAdapter(servers)
    # Both servers are stateless (arxiv keeps its papers on disk), so the
    # connection can close here: each tool call opens its own MCP session.
    async with mcp:
        tools = await mcp.list_tools()
    return tools, mcp


async def get_coder_mcp_tools():
    """Load tools from the Python code interpreter MCP server."""
    mcp = MCPAdapter(
        {
            "mcpServers": {
                "python": {"url": "http://localhost:8056/mcp/"},
            }
        }
    )
    # Each tool call opens its own MCP session, as before. Run the agent inside
    # `async with mcp:` if the code it runs must share variables between calls.
    async with mcp:
        tools = await mcp.list_tools()
    return tools, mcp


async def main():

    research_tools, _ = await get_research_mcp_tools()
    coder_tools, _ = await get_coder_mcp_tools()

    # Agents
    # name= puts the agent's name on each message it writes. Teammates see who
    # said what, and the router knows whose turn just ended.
    researcher_agent = create_agent(
        model=llm,
        tools=research_tools,
        name="researcher",
        system_prompt=f"You are the most amazing researcher in the world.\n\n{TEAM}\n\n{ROUTE_RULES}",
    )
    coder_agent = create_agent(
        model=llm,
        tools=coder_tools,
        name="coder",
        system_prompt=(
            "You are the most amazing software developer in the world. "
            "Run the whole script with the code interpreter before you hand it on. "
            "If a package is missing, install it and run the script again. "
            "Keep the run short (a few seconds), and show the output.\n\n"
            f"{TEAM}\n\n{ROUTE_RULES}"
        ),
    )
    # No tools: the reviewer reads the shared conversation, also the coder's run output.
    reviewer_agent = create_agent(
        model=llm,
        tools=[],
        name="reviewer",
        system_prompt=(
            "You are the most strict reviewer in the world. Check that the summary "
            "is about a real arXiv paper, and that the code implements its main "
            "algorithm. Then find the coder's last code interpreter call in the "
            "conversation: it must run the whole script, and its output must show "
            "no error. Do not trust what the coder says, trust the tool output. "
            "If something is missing or broken, "
            "say what and send it to the teammate who can fix it. Ask for at most "
            f"two rounds of fixes.\n\n{TEAM}\n\n"
            "If everything is good, do not send the work on. Write the final answer "
            "for the user instead: the paper, its key findings, and the script. "
            f"Prefix it with {FINAL_ANSWER} and write no NEXT line."
        ),
    )

    # GRAPH

    # State
    class State(TypedDict):
        messages: Annotated[list, add_messages]

    # Build the graph
    builder = StateGraph(State)
    builder.add_node("researcher", researcher_agent)
    builder.add_node("coder", coder_agent)
    builder.add_node("reviewer", reviewer_agent)

    # If an agent forgets the NEXT line, the work goes on in the usual order.
    default_next = {"researcher": "coder", "coder": "reviewer", "reviewer": "coder"}

    # One router for all three agents.
    def decide_next_agent(state: State) -> Literal["researcher", "coder", "reviewer", "__end__"]:
        last_message = state["messages"][-1]
        speaker = last_message.name  # set by create_agent(name=...)
        text = last_message.text if isinstance(last_message, AIMessage) else ""

        if speaker == "reviewer" and FINAL_ANSWER in text:
            return END

        picks = re.findall(r"NEXT:\s*\**\s*(researcher|coder|reviewer)", text, re.IGNORECASE)
        if picks and picks[-1].lower() != speaker:
            return picks[-1].lower()
        return default_next[speaker]

    builder.add_edge(START, "researcher")
    # The list is every place this agent can send the work. It also draws the graph.
    builder.add_conditional_edges("researcher", decide_next_agent, ["coder", "reviewer"])
    builder.add_conditional_edges("coder", decide_next_agent, ["researcher", "reviewer"])
    builder.add_conditional_edges("reviewer", decide_next_agent, ["researcher", "coder", END])

    # Graph object
    graph = builder.compile()

    # Visualize the graph
    visualize(graph, "graph.png")

    # ---------------------------
    # Run the graph
    # ---------------------------

    conversation = {
        "messages": [
            {
                "role": "user",
                "content": "Find for me a recent research paper on arxiv about reinforcement learning, summarize its key findings, and write a Python script that implements a basic version of the main algorithm discussed in the paper.",
            }
        ],
    }

    # With three agents, a loop is easy (coder <-> reviewer forever). The limit
    # stops each graph run after 30 steps: the team (one step = one agent turn)
    # and each agent inside it (its own model and tool steps).
    config = {"recursion_limit": 30}

    final_answer = None
    try:
        async for namespace, data in graph.astream(
            conversation,
            config,
            stream_mode="updates",
            subgraphs=True,
        ):
            # namespace is empty for the team graph, ("coder:<id>",) inside an agent
            agent = namespace[-1].split(":")[0] if namespace else None

            for node_name, node_data in data.items():
                messages = (node_data or {}).get("messages", [])

                if agent is None:
                    # The team graph: one agent's turn just ended
                    next_agent = decide_next_agent({"messages": messages})
                    print(f"\n{'='*60}\n🔁 {node_name} is done → next: {next_agent}\n{'='*60}")
                    if next_agent == END:
                        # only the part for the user, without the review notes
                        final_answer = messages[-1].text.split(FINAL_ANSWER, 1)[-1].strip()
                    continue

                for message in messages:
                    if isinstance(message, AIMessage):
                        for tc in message.tool_calls:
                            print(f"🔷 [{agent}] 🔧 {tc['name']} {str(tc['args'])[:200]}")
                        if message.text:
                            print(f"🔷 [{agent}] 💬 {message.text[:500]}")
                    elif isinstance(message, ToolMessage):
                        print(f"🔷 [{agent}] ✅ {message.name}: {str(message.content)[:300]}")
    except GraphRecursionError:
        print(f"\n⛔ Stopped after {config['recursion_limit']} steps without a final answer.")

    if final_answer:
        print(f"\n{'='*60}\n🏁 FINAL ANSWER\n{'='*60}\n{final_answer}")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
