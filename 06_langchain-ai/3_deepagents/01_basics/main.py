from langchain.agents.middleware import TodoListMiddleware

from deepagents import create_deep_agent
from model import get_model

llm = get_model()

# No tools passed in - a deep agent already comes with:
#   ls / read_file / write_file /
#   edit_file / delete / glob / grep     (virtual filesystem in agent state)
#   execute                              (shell - offered only on a sandbox backend, so not here)
#   task                                 (sub-agent delegation)
#
# Planning is opt-in since deepagents 0.7: TodoListMiddleware adds the
# write_todos tool and the "todos" key in the state.
agent = create_deep_agent(
    model=llm,
    middleware=[TodoListMiddleware()],
    system_prompt=(
        "You are a helpful writing assistant. "
        "For multi-step requests: first plan your work with the write_todos tool, "
        "then save your output with the write_file tool."
    ),
)

result = agent.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content": (
                    "Use the write_todos tool to plan this work first, then execute it: "
                    "write a haiku about mountains and a haiku about the sea, "
                    "and save them as /haiku_mountains.txt and /haiku_sea.txt. "
                    "Keep your todo statuses up to date as you go."
                ),
            }
        ]
    },
    # deepagents defaults to recursion_limit=9999 (sized for frontier models);
    # cap it so a confused local model fails fast instead of looping for an hour
    config={"recursion_limit": 50},
)

print("\n---- Conversation steps ----")
for message in result["messages"]:
    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        for tool_call in tool_calls:
            print(f"[{type(message).__name__}] -> {tool_call['name']}({tool_call['args']})")
    else:
        print(f"[{type(message).__name__}] {str(message.content)[:200]}")

# The todo list the agent maintained for itself
print("\n---- Todos ----")
for todo in result.get("todos", []):
    print(f"[{todo['status']}] {todo['content']}")

# The default StateBackend keeps "files" in agent state (ephemeral, per-run)
print("\n---- Files ----")
for path, file_data in result.get("files", {}).items():
    print(f"{path}:\n{file_data['content']}\n")

print("---- Final answer ----")
print(result["messages"][-1].content)
