from langchain_core.messages import ToolMessage
from langchain_core.tools import tool

from deepagents import create_deep_agent
from model import get_model


# Custom tools are plain LangChain @tool functions. They are ADDED to the
# built-in suite (write_todos, filesystem tools, task) - they never replace it.
@tool
def get_weather(city: str) -> str:
    """Get the current weather for a city."""
    mock_data = {
        "prague": "22°C, sunny",
        "london": "16°C, light rain",
        "tokyo": "28°C, humid",
    }
    return mock_data.get(city.lower(), f"No weather data for {city}")


@tool
def get_stock_price(ticker: str) -> str:
    """Get the latest stock price for a ticker symbol."""
    mock_data = {
        "MSFT": "512.30 USD",
        "AAPL": "231.15 USD",
        "NVDA": "178.90 USD",
    }
    return mock_data.get(ticker.upper(), f"Unknown ticker {ticker}")


llm = get_model()

agent = create_deep_agent(
    model=llm,
    tools=[get_weather, get_stock_price],
    system_prompt=(
        "You are a helpful assistant. Use the available tools to answer with "
        "real data instead of guessing. Save reports with the write_file tool."
    ),
)

# Streaming by agent steps (stream_mode="updates"), same as in earlier lessons
for step in agent.stream(
    {
        "messages": [
            {
                "role": "user",
                "content": (
                    "What is the weather in Prague and London, and the MSFT stock price? "
                    "Write a one-paragraph summary to /report.txt."
                ),
            }
        ]
    },
    stream_mode="updates",
    config={"recursion_limit": 50},  # fail fast if a local model gets stuck
):
    for node_name, node_output in step.items():
        messages = (node_output or {}).get("messages", [])
        if not messages:
            continue  # a middleware hook (before_agent, after_agent) - no messages
        print(f"\n===== Step: {node_name} =====")
        for message in messages:
            tool_calls = getattr(message, "tool_calls", None)
            if tool_calls:
                for tool_call in tool_calls:
                    print(f"  Tool Call: {tool_call['name']}({tool_call['args']})")
            elif isinstance(message, ToolMessage):
                print(f"  Tool Result: {str(message.content)[:200]}")
            elif getattr(message, "content", None):
                print(f"  Response: {message.content}")
