import os
from langchain_community.tools.tavily_search import TavilySearchResults
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv, find_dotenv
from langchain.agents import create_agent
from visualizer import visualize
from handoff import transfer_to_summarizer
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning
from fastmcp.client.group import ClientGroup

_ = load_dotenv(find_dotenv())  # read local .env file


async def get_research_mcp_tools():
    """Load tools from Tavily MCP server."""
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



async def create_researcher_agent():
    """Create a researcher agent with access to web search tools."""

    # model
    llm = ChatOpenAI(model="gpt-5.4-nano", temperature=0)

    # tools
    research_tools, _ = await get_research_mcp_tools()

    # agent
    researcher_agent = create_agent(
        model=llm,
        tools=research_tools + [transfer_to_summarizer],
        system_prompt="You are a web researcher. If you or any of the other assistants have the final answer or deliverable, prefix your response with [[[[FINAL ANSWER]]]] so the team knows to stop.",
        name="researcher",
    )

    # Visualize the agent graph
    # visualize(researcher_agent, "researcher_agent.png")

    return researcher_agent
