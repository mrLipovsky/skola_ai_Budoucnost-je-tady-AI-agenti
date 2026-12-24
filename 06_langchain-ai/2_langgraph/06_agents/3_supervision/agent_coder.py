from langchain_openai import ChatOpenAI
from dotenv import load_dotenv, find_dotenv
from langchain.agents import create_agent
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning

_ = load_dotenv(find_dotenv())  # read local .env file


async def get_coder_mcp_tools():
    """Load tools from Tavily MCP server."""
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


async def create_coder_agent():
    """Create a coder agent with access to a Python REPL tool."""

    # tools
    coder_tools, _ = await get_coder_mcp_tools()

    # model
    llm = ChatOpenAI(model="gpt-5.4-nano", temperature=0)

    # agent
    coder_agent = create_agent(
        model=llm,
        tools=coder_tools,
        system_prompt="You are a coder, you can write any code, prefered language is Python. If you or any of the other assistants have the final answer or deliverable, prefix your response with [[[[FINAL ANSWER]]]] so the team knows to stop.",
    )

    return coder_agent
