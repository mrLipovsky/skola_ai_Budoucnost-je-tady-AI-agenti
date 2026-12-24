import os
from langchain_openai import ChatOpenAI
from langchain.mcp import MCPAdapter  # beta: the import prints a LangChainBetaWarning
from dotenv import load_dotenv
import asyncio

load_dotenv()

# MCP servers - the same "mcpServers" JSON as in Claude Desktop or Cursor.
# One server here. Lesson 12 adds a second one.
MCP_CONFIG = {
    "mcpServers": {
        "playwright": {
            "command": "npx",
            "args": ["@playwright/mcp@latest"],
        },
    }
}


async def main():

    # connect, read the tool list, convert each MCP tool to a LangChain tool.
    # We only READ the tools here, so the connection can close right after.
    # Lesson 12 CALLS them, so there it stays open for the whole run.
    async with MCPAdapter(MCP_CONFIG) as mcp:
        tools = await mcp.list_tools()

    # model - gemma 4 (e4b) running locally in Unsloth Studio
    llm = ChatOpenAI(
        model="unsloth/gemma-4-E4B-it-qat-GGUF",
        base_url="http://localhost:8888/v1",
        api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
        max_tokens=8192,  # thinking spends the same budget as the answer
    )

    llm_with_tools = llm.bind_tools(tools)

    conversation = [
        {
            "role": "system",
            "content": (
                "You are an AI assistant with access to a web browser through "
                "tools. You cannot answer questions about live data (such as "
                "current stock prices) from memory. Whenever you need current "
                "information, call the appropriate browser tool to look it up "
                "instead of replying from memory."
            ),
        },
        {
            "role": "user",
            "content": "What is the current price of MSFT? Look it up on the web.",
        },
    ]

    # call model
    res = llm_with_tools.invoke(conversation)
    print("---- Response ----")
    print(res.content)
    print(res.tool_calls)


if __name__ == "__main__":
    asyncio.run(main())
