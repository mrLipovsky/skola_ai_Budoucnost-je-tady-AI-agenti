"""Skills  (FastMCP 3.0.0+).

A "skill" is a DIRECTORY of instructions that teaches an assistant how to do
something — a SKILL.md plus supporting files.

    skills/
    ├── book-review/
    │   ├── SKILL.md        <- frontmatter + instructions
    │   └── checklist.md    <- supporting file
    └── shelving/
        └── SKILL.md

Providers:
    SkillProvider(path)               - one skill directory
    SkillsDirectoryProvider(roots=…)  - a tree of them; earlier roots win
    ClaudeSkillsProvider()            - ~/.claude/skills
    CursorSkillsProvider()            - ~/.cursor/skills
    VSCodeSkillsProvider()            - ~/.copilot/skills

We serve OUR OWN skills/ folder rather than pointing at ~/.claude/skills, so
the lesson is self-contained and you can see exactly what a skill looks like.

Not available in the official SDK — there is no skills code in mcp 2.0.0.
"""

from pathlib import Path

from fastmcp import FastMCP
from fastmcp.server.providers.skills import SkillsDirectoryProvider

mcp = FastMCP("skills-demo")

mcp.add_provider(
    SkillsDirectoryProvider(
        roots=[
            Path(__file__).parent / "skills",   # project-level wins
            # Path.home() / ".claude" / "skills",  # user-level fallback
        ]
    )
)

if __name__ == "__main__":
    mcp.run(show_banner=False)
