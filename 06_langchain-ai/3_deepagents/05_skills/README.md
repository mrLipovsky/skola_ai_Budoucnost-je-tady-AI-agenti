# 5 — Skills

Skills implement Anthropic's **Agent Skills** pattern: reusable behavior
packaged as a folder with a `SKILL.md` file —

```
skills/
└── status-report/
    └── SKILL.md    # YAML frontmatter (name, description) + instructions
```

The key idea is **progressive disclosure**:

1. At startup only each skill's `name` + `description` goes into the system
   prompt (a few tokens per skill — you can ship dozens).
2. When a task matches, the agent uses `read_file` to open the full
   `SKILL.md` and follows its instructions.

Skills are loaded through the **backend** (lesson 4), so here a
`FilesystemBackend` rooted at this lesson folder exposes `./skills/` as
`/skills/`. Watch the output: the agent first reads the skill, then produces
the report in exactly the mandated format (emoji status, risks table, …).

## Run

```bash
uv run main.py
```
