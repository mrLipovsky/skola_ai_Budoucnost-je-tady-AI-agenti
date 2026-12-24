from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from model import get_model

# Skills = Anthropic's "Agent Skills" pattern: reusable instructions packaged
# as folders with a SKILL.md (YAML frontmatter + markdown body).
#
# Progressive disclosure: only each skill's name + description is injected
# into the system prompt. The agent read_file's the full SKILL.md on demand,
# when (and only when) the task calls for it - keeping the context small.
LESSON_DIR = Path(__file__).parent

llm = get_model()

agent = create_deep_agent(
    model=llm,
    # skills are read through the backend -> use a FilesystemBackend rooted
    # at this lesson folder, so "/skills/" = ./skills/ on disk
    backend=FilesystemBackend(root_dir=LESSON_DIR, virtual_mode=True),
    skills=["/skills/"],
    system_prompt="You are a project management assistant.",
)

result = agent.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content": (
                    "Write a status report for the project 'Website Redesign': "
                    "the new landing page shipped this week, but the payment provider "
                    "integration is delayed and might slip the launch date. "
                    "Save it as /output/website_redesign_report.md."
                ),
            }
        ]
    },
    config={"recursion_limit": 50},  # fail fast if a local model gets stuck
)

# Did the agent actually open the skill before writing?
print("---- Skill usage ----")
for message in result["messages"]:
    for tool_call in getattr(message, "tool_calls", None) or []:
        if "SKILL" in str(tool_call.get("args", "")):
            print(f"Agent read the skill: {tool_call['name']}({tool_call['args']})")

report = LESSON_DIR / "output" / "website_redesign_report.md"
print(f"\n---- {report.name} ----")
print(report.read_text() if report.exists() else "(report not written)")
