import asyncio
import os
from dotenv import load_dotenv, find_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph
from visualizer import visualize
from langgraph.graph import START, END
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning
from subgraph.main_subgraph import my_subgraph, vector_store
from state import State

_ = load_dotenv(find_dotenv())  # read local .env file


# Model - gemma 4 (e4b) running locally in LM Studio
llm = ChatOpenAI(
    model="google/gemma-4-e4b",
    base_url="http://localhost:1234/v1",
    api_key="lmstudio",  # LM Studio does not require a real API key
)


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


# ---------------------------
# Define the graph
# ---------------------------


# Prepare query node
def PrepareQueryNode(state: State):
    print("PrepareQueryNode")
    print(state)

    messages = [
        {
            "role": "system",
            "content": "Rewrite the user question into a SHORT web search query of at most 12 words. Return only the query text, with no explanation or quotes.",
        },
        {
            "role": "user",
            "content": f"User question: {state['question']}",
        },
    ]
    response = llm.invoke(messages)
    return {"query": response.content}


# API Call node (API call)
async def ApiCallNode(state: State):
    print("ApiCallNode")
    print(state)

    mcp_tools, mcp_client = await get_mcp_tools()
    # Use the tavily_search tool directly.
    # Tavily rejects queries longer than 400 chars, so cap it as a safety net.
    query = state["query"][:400]
    tavily_search = next(tool for tool in mcp_tools if "search" in tool.name.lower())
    search_result = await tavily_search.ainvoke({"query": query})
    return {"search": search_result}


# Summarize node (LLM call)
def SummarizeNode(state: State):
    print("SummarizeNode")
    messages = [
        {
            "role": "system",
            "content": "You are an AI assistant focused on summarizing!",
        },
        {
            "role": "user",
            "content": f"""
            Summarize for me information below.

            Web search:
            ===
            {state['search']}
            ===

            RAG:
            ===
            {state['answer']}
            ===
            """,
        },
    ]
    response = llm.invoke(messages)
    return {"summarization": response}


# Log node
def LogNode(state: State):
    print("LogNode")
    print(state)
    # return state
    pass


# Build the graph
builder = StateGraph(State)
builder.add_node("prepareQuery", PrepareQueryNode)
builder.add_node("apicall", ApiCallNode)
builder.add_node("rag", my_subgraph)
builder.add_node("summarize", SummarizeNode)
builder.add_node("log", LogNode)

builder.add_edge(START, "prepareQuery")
builder.add_edge("prepareQuery", "apicall")
builder.add_edge("prepareQuery", "rag")
builder.add_edge("apicall", "summarize")
builder.add_edge("rag", "summarize")
builder.add_edge("summarize", "log")
builder.add_edge("log", END)

# Graph object
graph = builder.compile()

# Visualize the graph
visualize(graph, "graph.png")


# ---------------------------
# Run the graph
# ---------------------------


async def main():
    """Main async function to run the graph."""
    initial_state = {
        "question": "How does the Helix K-7 drone's flight range compare to typical consumer drones?"
    }
    result = await graph.ainvoke(initial_state)
    print("--------- Result ---------")
    print(result["summarization"].content)

    # Release the local Qdrant file lock cleanly (avoids a noisy destructor warning
    # when the interpreter shuts down).
    vector_store.client.close()


if __name__ == "__main__":
    asyncio.run(main())
