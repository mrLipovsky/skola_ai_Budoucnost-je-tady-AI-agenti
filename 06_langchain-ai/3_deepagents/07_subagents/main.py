from pathlib import Path

from langchain_core.messages import ToolMessage
from langchain_core.tools import tool

from deepagents import create_deep_agent
from model import get_model

# Needed only when you uncomment the optional sub-agent keys further down:
# from langchain.agents.middleware import ToolCallLimitMiddleware
# from langgraph.checkpoint.memory import InMemorySaver
# from deepagents import FilesystemPermission
# from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend

LESSON_DIR = Path(__file__).parent


@tool
def search_knowledge_base(query: str) -> str:
    """Search the internal knowledge base for facts about a topic."""
    knowledge = {
        "langgraph": (
            "LangGraph is a low-level orchestration framework for building stateful "
            "AI agents as graphs. It supports checkpointing, streaming, human-in-the-loop "
            "interrupts and is the foundation of LangChain's create_agent."
        ),
        "mcp": (
            "MCP (Model Context Protocol) is an open protocol by Anthropic that "
            "standardizes how applications provide tools, resources and prompts to LLMs. "
            "Servers can run locally (stdio) or remotely (HTTP)."
        ),
    }
    for key, text in knowledge.items():
        if key in query.lower():
            return text
    return "No results found."


llm = get_model()

# Declarative sub-agents: plain dicts. Each one runs with its OWN context
# window - the orchestrator only sees the sub-agent's final answer, not its
# intermediate tool calls. That is the whole point: context isolation.
#
# Required keys: name, description. Optional keys: system_prompt, tools,
# model, middleware, interrupt_on, permissions, skills, response_format, mode.
# The optional keys are shown commented out below - uncomment one to try it.
researcher = {
    "name": "researcher",
    "description": "Researches ONE topic in the knowledge base and reports concise findings.",
    "system_prompt": (
        "You are a researcher. Use search_knowledge_base to look up the topic "
        "you were given, then reply with 2-3 concise bullet points. "
        "Your reply goes to another agent, not a human."
    ),
    "tools": [search_knowledge_base],
    # "model": ... - a sub-agent may use a different model; omitted = parent's model
    #
    # middleware: runs AFTER the default sub-agent stack. Here it stops the
    # researcher after 3 searches, so a confused local model cannot loop.
    # "middleware": [ToolCallLimitMiddleware(tool_name="search_knowledge_base", run_limit=3)],
    #
    # interrupt_on: human-in-the-loop for THIS sub-agent only - pause before
    # every search, so a human can approve it. Needs the checkpointer and the
    # thread_id below (06_human_in_loop shows how to resume).
    # Omitted = the main agent's interrupt_on.
    # "interrupt_on": {"search_knowledge_base": True},
    #
    # permissions: rules for the built-in file tools (ls, read_file, write_file,
    # edit_file, glob, grep). First match wins. Here the researcher can read
    # files but not write them - like Codex `sandbox_mode = "read-only"`.
    # Omitted = the main agent's rules. Set = replaces them completely.
    # "permissions": [FilesystemPermission(operations=["write"], paths=["/**"], mode="deny")],
}

writer = {
    "name": "writer",
    "description": "Turns research notes into a short, well-structured article.",
    "system_prompt": (
        "You are a technical writer. Turn the notes you receive into a short "
        "article (2 paragraphs, with a title). Reply with the article only."
    ),
    # skills (05_skills): this sub-agent's OWN skill folders (./skills/article-writing/).
    # A custom sub-agent does NOT get the main agent's skills=... - only the
    # built-in general-purpose sub-agent does. Skills are read through the
    # backend, so this needs the backend below.
    # "skills": ["/skills/"],
}

agent = create_deep_agent(
    model=llm,
    subagents=[researcher, writer],
    system_prompt=(
        "You are an orchestrator. You never research or write yourself. "
        "Delegate research to the 'researcher' sub-agent (one topic per task call) "
        "and writing to the 'writer' sub-agent, using the task tool. "
        "Finally save the article with write_file."
    ),
    # For the writer's "skills" - a CompositeBackend (04_backends): /skills/...
    # is read from ./skills/ on disk, everything else (like /article.md) stays
    # in the agent state as before.
    # backend=CompositeBackend(
    #     default=StateBackend(),
    #     routes={"/skills/": FilesystemBackend(root_dir=LESSON_DIR / "skills", virtual_mode=True)},
    # ),
    #
    # For the researcher's "interrupt_on": a paused run must be saved somewhere.
    # checkpointer=InMemorySaver(),
)

result = None
# deepagents raises the recursion limit to 9999 (deep agents run many steps).
# With a small local model it is safer to cap it so a confused run fails fast.
for step in agent.stream(
    {
        "messages": [
            {
                "role": "user",
                "content": (
                    "Create a short article about how LangGraph and MCP relate to AI agents. "
                    "Save it as /article.md."
                ),
            }
        ]
    },
    stream_mode="values",
    config={
        "recursion_limit": 50,
        # For the researcher's "interrupt_on": a checkpointer needs a thread.
        # "configurable": {"thread_id": "subagents-demo"},
    },
):
    if "__interrupt__" in step:
        # Only with "interrupt_on": the sub-agent paused before a tool call.
        for action in step["__interrupt__"][0].value["action_requests"]:
            print(f"[paused] sub-agent wants to run {action['name']}({action['args']})")
        continue
    result = step
    message = step["messages"][-1]
    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        for tool_call in tool_calls:
            if tool_call["name"] == "task":
                print(f"[task] -> sub-agent '{tool_call['args'].get('subagent_type')}': "
                      f"{str(tool_call['args'].get('description'))[:120]}")
            else:
                print(f"[tool] -> {tool_call['name']}({str(tool_call['args'])[:120]})")
    elif isinstance(message, ToolMessage):
        print(f"[result] {str(message.content)[:150]}")

print("\n---- /article.md ----")
print(result.get("files", {}).get("/article.md", {}).get("content", "(not written)"))
