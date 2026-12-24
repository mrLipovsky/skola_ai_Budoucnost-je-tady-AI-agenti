"""Middlewares that give the agent tools - a plan, a file search, a shell.

A middleware can bring its own tools (AgentMiddleware.tools) and its own
state keys. You do not write the tools - you add the middleware.

    TodoListMiddleware              tool write_todos + a system prompt about
                                    planning. The plan lives in state["todos"].
    FilesystemFileSearchMiddleware  tools glob_search + grep_search, locked
                                    to one folder (root_path).
    ShellToolMiddleware             tool shell: one shell session that stays
                                    open for the whole run (before_agent opens
                                    it, after_agent closes it).

The shell runs in a container (DockerExecutionPolicy): no network, and only
the workspace/ folder is mounted. Never give a model a shell on your own
machine (HostExecutionPolicy) unless the machine is a throw-away sandbox.
end_output_with_newline is our own small wrap_tool_call. It works around a
shell bug in langchain 1.4.7 (see the comment there).

    uv run 7_agent_tools.py      # part 2 and 3 need Podman (or Docker) running
"""

from pathlib import Path

from langchain.agents import create_agent
from langchain.agents.middleware import (
    DockerExecutionPolicy,
    FilesystemFileSearchMiddleware,
    ShellToolMiddleware,
    TodoListMiddleware,
    wrap_tool_call,
)

from model import llm, title

WORKSPACE = Path(__file__).parent / "workspace"

SYSTEM_PROMPT = (
    "You are a data assistant for an online shop. Use the tools. Do not ask, just call them. "
    "Answer in a few short sentences."
)
# E4B guesses file names ('shipping policy') and fills include with values that
# match nothing ('*.md,*.txt', '/returns_policy.md'). These lines fix both.
SEARCH_PROMPT = (
    " To find files, ALWAYS call glob_search with pattern '**/*' first. Never guess a file name. "
    "To read a file, call grep_search with pattern '.', path set to the file, for example "
    "'/orders.csv', and output_mode='content'. Never set include."
)
# without it, E4B sometimes sends Python code to bash
SHELL_PROMPT = f" The shell tool runs bash commands, not Python code. It starts in {WORKSPACE}."


@wrap_tool_call
def show_tool_calls(request, handler):
    call = request.tool_call
    args = ", ".join(f"{key}={value!r}" for key, value in call["args"].items() if key != "todos")
    print(f"   tool: {call['name']}({args})")
    return handler(request)


@wrap_tool_call
def end_output_with_newline(request, handler):
    # langchain 1.4.7 bug (github.com/langchain-ai/langchain/issues/39363): when the
    # output has no final newline - printf "%.2f" - the shell never sees its end
    # marker. The call waits 30 s, returns nothing, and the shell restarts.
    # Fix: run `echo` after every command, and keep the command's exit code.
    call = request.tool_call
    if call["name"] == "shell" and call["args"].get("command"):
        command = f"{call['args']['command']}\n__rc=$?; echo; (exit $__rc)"
        request = request.override(tool_call={**call, "args": {**call["args"], "command": command}})
    return handler(request)


def ask(agent, question: str) -> dict:
    print(f"YOU:   {question}")
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    print(f"AGENT: {result['messages'][-1].text}")
    return result


def shell() -> list:
    return [
        ShellToolMiddleware(
            workspace_root=WORKSPACE,  # mounted into the container at the same path
            execution_policy=DockerExecutionPolicy(
                binary="podman",  # any docker-compatible CLI. Here: Podman, not Docker Desktop
                image="python:3.12-slim-trixie",  # the default image (alpine) has no /bin/bash
                network_enabled=False,  # the default - the model cannot download anything
            ),
        ),
        end_output_with_newline,
    ]


# --- 1. FilesystemFileSearchMiddleware ------------------------------------------
title("1) FilesystemFileSearchMiddleware - glob and grep, inside workspace/ only")

agent = create_agent(
    model=llm,
    system_prompt=SYSTEM_PROMPT + SEARCH_PROMPT,
    middleware=[FilesystemFileSearchMiddleware(root_path=str(WORKSPACE)), show_tool_calls],
)
ask(agent, "Which policy file is about returns, and how many days does a customer have to return an item?")

# --- 2. ShellToolMiddleware -----------------------------------------------------
title("2) ShellToolMiddleware - a shell in a Podman container")

agent = create_agent(
    model=llm,
    system_prompt=SYSTEM_PROMPT + SHELL_PROMPT,
    # show_tool_calls first = outer layer: it prints the command as the MODEL wrote it
    middleware=[show_tool_calls, *shell()],
)
ask(agent, "How many orders are in orders.csv, and what is their total in EUR? Use the shell.")

# --- 3. TodoListMiddleware - plan first, then work ------------------------------
title("3) TodoListMiddleware + shell - a plan for a 3-step task")

agent = create_agent(
    model=llm,
    system_prompt=SYSTEM_PROMPT + SHELL_PROMPT,
    middleware=[TodoListMiddleware(), show_tool_calls, *shell()],
)
result = ask(
    agent,
    # name the files: with "the shipping policy", E4B guesses a file called 'shipping policy'
    "Make a short report: 1) count the orders per country in orders.csv, "
    "2) read the delivery time for each of those countries in shipping_policy.md, "
    "3) give me one line per country with both numbers. Write a todo list first.",
)
print("\nThe plan in state['todos'] at the end:")
for todo in result.get("todos", []):
    print(f"   [{todo['status']:<11}] {todo['content']}")

print(
    "\nTakeaway: one line in middleware=[...] gives the agent a tool AND the "
    "prompt that explains it. The shell is the strongest tool here - so it gets "
    "a container, no network, and one mounted folder."
)
