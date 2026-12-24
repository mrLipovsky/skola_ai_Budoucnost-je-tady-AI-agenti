"""
Code Review — Pipeline with feedback loops

Pattern: A Coder writes code, a Reviewer checks it, and a Tester
validates it. Crucially, the Reviewer can send code back to the
Coder for fixes, and the Tester can send code back to the Reviewer
if tests fail — creating feedback loops in the pipeline.

  Coder ──► Reviewer ──► Tester
    ▲          │            │
    └──────────┘            │
               ▲            │
               └────────────┘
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


@tool
def run_linter(code: str) -> str:
    """Run a simple linter on the code. Returns issues found."""
    issues = []
    for i, line in enumerate(code.split("\n"), 1):
        if len(line) > 80:
            issues.append(f"  Line {i}: exceeds 80 chars ({len(line)} chars)")
        if "eval(" in line:
            issues.append(f"  Line {i}: use of eval() is discouraged")
        if "import *" in line:
            issues.append(f"  Line {i}: wildcard import detected")
    if not issues:
        return "Linter passed: no issues found."
    return "Linter issues:\n" + "\n".join(issues)


@tool
def run_tests(code: str) -> str:
    """Run basic validation tests on the code. Returns pass/fail."""
    checks = []
    has_function = "def " in code
    has_docstring = '"""' in code or "'''" in code
    has_return = "return " in code
    has_type_hints = ": " in code and "->" in code

    if has_function:
        checks.append("  [PASS] Contains function definition")
    else:
        checks.append("  [FAIL] No function definition found")

    if has_docstring:
        checks.append("  [PASS] Has docstring")
    else:
        checks.append("  [FAIL] Missing docstring")

    if has_return:
        checks.append("  [PASS] Has return statement")
    else:
        checks.append("  [WARN] No return statement")

    if has_type_hints:
        checks.append("  [PASS] Has type hints")
    else:
        checks.append("  [WARN] Missing type hints")

    failed = any("[FAIL]" in c for c in checks)
    status = "FAILED" if failed else "PASSED"
    return f"Test results ({status}):\n" + "\n".join(checks)


# ── Handoff tools (with feedback loops) ──────────────────────────

# Forward pipeline
transfer_to_reviewer = create_handoff_tool(
    agent_name="reviewer",
    description="Send code to the Reviewer for code review.",
)
transfer_to_tester = create_handoff_tool(
    agent_name="tester",
    description="Send reviewed code to the Tester for validation.",
)

# Feedback loops
send_back_to_coder = create_handoff_tool(
    agent_name="coder",
    description="Send code back to the Coder for fixes based on review feedback.",
)
send_back_to_reviewer = create_handoff_tool(
    agent_name="reviewer",
    description="Send code back to the Reviewer — tests revealed issues that need re-review.",
)

# ── Agents ───────────────────────────────────────────────────────

coder = create_agent(
    model,
    tools=[transfer_to_reviewer],
    system_prompt=(
        "You are a Coder. When given a task:\n"
        "1. Write clean, well-documented Python code with type hints and docstrings.\n"
        "2. Send it to the Reviewer.\n\n"
        "If you receive feedback from the Reviewer, fix the issues and resubmit.\n"
        "Present your code in a clear code block."
    ),
    name="coder",
)

reviewer = create_agent(
    model,
    tools=[run_linter, transfer_to_tester, send_back_to_coder],
    system_prompt=(
        "You are a Code Reviewer. When you receive code:\n"
        "1. Run the linter using run_linter.\n"
        "2. Check for code quality, naming, structure, and best practices.\n"
        "3. If there are significant issues, send it back to the Coder with feedback.\n"
        "4. If the code looks good, send it to the Tester.\n\n"
        "Be constructive but thorough."
    ),
    name="reviewer",
)

tester = create_agent(
    model,
    tools=[run_tests, send_back_to_reviewer],
    system_prompt=(
        "You are a Tester. When you receive reviewed code:\n"
        "1. Run tests using run_tests.\n"
        "2. If tests PASS, congratulate the team and present the final code.\n"
        "3. If tests FAIL, send it back to the Reviewer with failure details.\n\n"
        "Be objective and report results clearly."
    ),
    name="tester",
)

# ── Swarm ────────────────────────────────────────────────────────

workflow = create_swarm(
    [coder, reviewer, tester],
    default_active_agent="coder",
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
    config = {"configurable": {"thread_id": "code-review-1"}}

    print("\n>>> Code Review Pipeline: Coder → Reviewer → Tester (with feedback loops)")
    await stream_conversation(
        [
            {
                "role": "user",
                "content": (
                    "Write a Python function that calculates the nth Fibonacci number "
                    "using memoization."
                ),
            }
        ],
        config,
    )


if __name__ == "__main__":
    asyncio.run(main())
