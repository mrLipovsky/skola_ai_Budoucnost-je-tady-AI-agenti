"""E-commerce - a shopping assistant for an online outdoor shop.

The shop exposes its catalog, policies and cart as an MCP server
(../store_mcp_server). The agent connects to it, adds one tool of its own,
and remembers the whole conversation, so "the cheaper ones" and "my size"
mean something three messages later.

Building blocks: MCP tools (lesson 12) + custom tool (lesson 11)
+ memory with a checkpointer and a thread_id (lesson 15).

One agent, two doors: main.py (the terminal) and server.py (the web UI).
They differ in how they reach the shop's server and in the checkpointer.
"""

import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from tools import convert_shoe_size

load_dotenv()

# model - gemma 4 (e4b), asked for by ALIAS from the AI gateway
# (ai-gateway repo, litellm/ on :24000). The gateway decides which engine
# answers the alias - for unsloth-gemma4-e4b that is Unsloth Studio.
# in a container, the environment sets these (see ../k8s/backend.yaml)
llm = ChatOpenAI(
    model=os.environ.get("MODEL_NAME", "unsloth-gemma4-e4b"),
    base_url=os.environ.get("LITELLM_BASE_URL", "http://localhost:24000/v1"),
    api_key=os.environ.get("LITELLM_API_KEY", "sk-litellm-master"),  # the gateway's master key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

SYSTEM_PROMPT = (
    "You are the shopping assistant of Peak & Trail, an online outdoor shop. "
    "The shop uses EU sizes: convert US or UK sizes with convert_shoe_size. "
    "Recommend only products returned by the tools, with their real price. "
    "Recommend at most 2 products and say in one line why each one fits. "
    "For colors, sizes and stock, call get_product. For policies, call "
    "get_store_policy. Do not ask questions you can answer with a tool. "
    "Talk to the shopper directly, in 1-3 short sentences."
)


def build_agent(store_tools: list, checkpointer):
    """The shop's MCP tools + our own size chart. The checkpointer is the memory."""
    return create_agent(
        model=llm,
        tools=[*store_tools, convert_shoe_size],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer,  # memory: the whole chat, per thread_id
    )
