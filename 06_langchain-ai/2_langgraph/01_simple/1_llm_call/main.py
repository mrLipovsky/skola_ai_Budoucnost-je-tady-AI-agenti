import asyncio
import os
from dotenv import load_dotenv, find_dotenv
from typing_extensions import TypedDict
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph
from visualizer import visualize
from langgraph.graph import START, END
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning

_ = load_dotenv(find_dotenv())  # read local .env file


# Model
llm = ChatOpenAI(model="gpt-5.4-nano")


# ============================================================================
# MCP CLIENT SETUP
# ============================================================================


def get_tavily_mcp_url():
    """Get Tavily MCP URL with API key."""
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise ValueError("TAVILY_API_KEY not found in environment")
    return f"https://mcp.tavily.com/mcp/?tavilyApiKey={api_key}"


async def get_mcp_tools():
    """Load tools from Tavily MCP server."""
    mcp = MCPAdapter(
        {
            "mcpServers": {
                "tavily": {"url": get_tavily_mcp_url()},
            }
        }
    )
    # Tavily is stateless, so the connection can close right after we read the
    # tools: each tool call then opens its own MCP session. A stateful server (a
    # browser, a cart) needs the whole run INSIDE `async with`.
    async with mcp:
        tools = await mcp.list_tools()
    return tools, mcp


# Global variable to store the Tavily search tool
tavily_search = None

# ---------------------------
# Define the graph
# ---------------------------


# State
class State(TypedDict):
    theme: str
    jokeText: str
    storyText: str
    memeText: str


# Joke node
def JokeNode(state: State):
    messages = [
        {"role": "system", "content": "You are a hilarious person!"},
        {"role": "user", "content": f"Generate a joke on theme: {state['theme']}"},
    ]
    response = llm.invoke(messages)
    return {"jokeText": response}


# Story node
def StoryNode(state: State):
    messages = [
        {"role": "system", "content": "You are a storyteller!"},
        {"role": "user", "content": f"Generate a story for theme: {state['theme']}"},
    ]
    response = llm.invoke(messages)
    return {"storyText": response}


# Meme node - uses Tavily MCP to search for memes
# MCP tools are async only, so this node is async (and the graph runs with ainvoke)
async def MemeNode(state: State):
    search_result = await tavily_search.ainvoke({"query": f"{state['theme']} meme"})

    messages = [
        {"role": "system", "content": "You are a meme searcher!"},
        {
            "role": "user",
            "content": f"Pick the best meme for theme '{state['theme']}' from these search results "
            f"and describe it, with its link:\n\n{search_result}",
        },
    ]
    response = await llm.ainvoke(messages)
    return {"memeText": response}


# Build the graph
builder = StateGraph(State)
builder.add_node("joke", JokeNode)
builder.add_node("story", StoryNode)
builder.add_node("meme", MemeNode)

builder.add_edge(START, "joke")
builder.add_edge("joke", "story")
builder.add_edge("story", "meme")
builder.add_edge("meme", END)

# Graph object
graph = builder.compile()

# Visualize the graph
visualize(graph, "graph.png")


# ---------------------------
# Run the graph
# ---------------------------


async def main():
    """Main async function to run the graph."""
    global tavily_search

    # Initialize MCP tools
    print("Initializing MCP connection to Tavily...")
    mcp_tools, mcp_client = await get_mcp_tools()
    print(f"Loaded {len(mcp_tools)} tools from Tavily MCP\n")

    # Use the search tool directly - the node calls it, not the model
    tavily_search = next(tool for tool in mcp_tools if "search" in tool.name.lower())

    theme = "space"
    initial_state = {"jokeText": "", "storyText": "", "memeText": "", "theme": theme}
    result = await graph.ainvoke(initial_state)
    print("JOKE:")
    print(result["jokeText"].content)
    print("\nSTORY:")
    print(result["storyText"].content)
    print("\nMEME:")
    print(result["memeText"].content)


if __name__ == "__main__":
    asyncio.run(main())
