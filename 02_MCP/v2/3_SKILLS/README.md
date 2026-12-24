# Chapter 3 — Skills *(FastMCP-only)*

📖 https://gofastmcp.com/servers/providers/skills
📖 https://modelcontextprotocol.io/docs/2026-07-28/develop/build-with-agent-skills

A **skill** is a directory of instructions that teaches an assistant how to do
something — a `SKILL.md` with YAML frontmatter, plus supporting files.

We serve our **own** `skills/` folder rather than pointing at
`~/.claude/skills`, so you can see exactly what a skill is made of:

```
skills/
├── book-review/
│   ├── SKILL.md        <- frontmatter + house style
│   └── checklist.md    <- supporting file
└── shelving/
    └── SKILL.md
```

## Run

```bash
cd 1_fastmcp && uv sync && uv run python client.py
```

```
resources:
  - skill://book-review/SKILL.md
  - skill://book-review/_manifest
  - skill://shelving/SKILL.md
  - skill://shelving/_manifest
```

## What actually gets exposed

⚠️ Worth knowing before you design around it: `SkillsDirectoryProvider`
publishes skills as **resources**, not tools or prompts. Each skill yields:

- `skill://<name>/SKILL.md` — the instructions
- `skill://<name>/_manifest` — a file listing with sizes and **sha256 hashes**

The manifest matters: it lets a client verify integrity and fetch supporting
files on demand rather than inlining a whole directory into context.

## Providers

```python
SkillProvider(path)                  # one skill directory
SkillsDirectoryProvider(roots=[...]) # a tree; EARLIER roots win
ClaudeSkillsProvider()               # ~/.claude/skills
CursorSkillsProvider()               # ~/.cursor/skills
VSCodeSkillsProvider()               # ~/.copilot/skills
```

The `roots` ordering is the useful bit — put the project folder first and the
user folder second, and a project can override a personal skill by name.

## Not in the official SDK

There is no skills code in `mcp` 2.0.0. A hand-rolled version is ~60 lines:
walk the directory, parse the frontmatter, publish each `SKILL.md` as a
resource. What you would be rebuilding is the manifest/hashing and the
root-precedence logic.
