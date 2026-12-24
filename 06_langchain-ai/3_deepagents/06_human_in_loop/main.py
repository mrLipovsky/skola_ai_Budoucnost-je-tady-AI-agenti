from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from deepagents import create_deep_agent
from model import get_model

llm = get_model()

# interrupt_on pauses the graph BEFORE the listed tools execute.
# This needs a checkpointer: the paused state must survive between invokes.
agent = create_deep_agent(
    model=llm,
    interrupt_on={"write_file": True},
    checkpointer=InMemorySaver(),
    system_prompt="You are a helpful assistant. Save requested notes with write_file.",
)

config = {"configurable": {"thread_id": "hitl-demo"}, "recursion_limit": 50}


def ask_human(action_requests: list[dict]) -> dict:
    """Show what the agent wants to do, and turn the answer into a decision."""
    print("\n---- Agent wants to run ----")
    for action in action_requests:
        print(f"tool: {action['name']}")
        print(f"args: {action['args']}")

    answer = input("\nApprove? [y/n] ").strip().lower()
    if answer == "y":
        return {"type": "approve"}
    # A reject can carry a reason. The model gets it as the tool result.
    # Other decision types: {"type": "edit", ...} and {"type": "respond", ...}
    return {"type": "reject", "message": "I do not want this note saved."}


result = agent.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content": "Save the note 'Ship the deepagents tutorial' to /note.txt.",
            }
        ]
    },
    config=config,
)

# The graph is now paused. The interrupt payload describes what the agent
# wants to do, so a human can review it. After a reject the agent can try
# again (another path, other words) - and every new write_file pauses the
# graph again. So keep asking until the run ends without a pause.
while "__interrupt__" in result:
    action_requests = result["__interrupt__"][0].value["action_requests"]
    decision = ask_human(action_requests)

    # Resume the SAME thread with one decision per pending action request.
    result = agent.invoke(
        Command(resume={"decisions": [decision for _ in action_requests]}),
        config=config,
    )

print("\n---- Final answer ----")
print(result["messages"][-1].content)

print("\n---- Files ----")
print(result.get("files", {}) or "(none - the write was rejected)")
