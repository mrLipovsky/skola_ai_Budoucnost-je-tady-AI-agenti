# 4. Claude Code — What Lives in `~/.claude`

Reference for where Claude Code stores things on disk: **session transcripts** (every message of every conversation) and **plugin marketplaces** pulled from GitHub.

Paths below are from a real macOS install (`~/.claude`, Claude Code 2.1.x).

## Quick Answers

| Question | Path |
|----------|------|
| All sessions / full message history | `~/.claude/projects/<encoded-cwd>/<session-uuid>.jsonl` |
| Just my typed prompts | `~/.claude/history.jsonl` |
| Currently running sessions | `~/.claude/sessions/<pid>.json` |
| Marketplaces pulled from GitHub | `~/.claude/plugins/marketplaces/<name>/` |
| Marketplace index (name → source) | `~/.claude/plugins/known_marketplaces.json` |
| Installed plugin payloads | `~/.claude/plugins/cache/<marketplace>/<plugin>/` |

---

## 1. Session Transcripts

```
~/.claude/projects/
  -Users-lukaskellerstein-Temp-claudetemp/
    0bd8eade-b6ba-454f-a62a-b748daed70af.jsonl    # one session
    1a37902e-afab-4d5c-b4b1-937debcad38d.jsonl
    1a37902e-afab-4d5c-b4b1-937debcad38d/         # sidechain/subagent data for that session
```

The directory name is the session's **working directory with `/` replaced by `-`**, so
`/Users/lukaskellerstein/Temp/claudetemp` → `-Users-lukaskellerstein-Temp-claudetemp`.
One `.jsonl` file per session, named by session UUID, one JSON object per line.

### Record types in a transcript

| `type` | Contains |
|--------|----------|
| `user` | Your message (`.message.content`) |
| `assistant` | Claude's reply, including tool calls |
| `attachment` | Pasted/attached content |
| `system` | System notices |
| `mode`, `permission-mode` | Mode switches during the session |
| `last-prompt` | Last prompt marker |
| `ai-title` | Auto-generated session title |
| `file-history-snapshot` | Pointer to edited-file snapshots |

Message bodies follow the Anthropic API shape: `.message.role` + `.message.content` blocks.

### Reading them

```bash
# newest sessions first, across all projects
ls -t ~/.claude/projects/*/*.jsonl | head

# sessions for one project only
ls -t ~/.claude/projects/-Users-lukaskellerstein-Temp-claudetemp/*.jsonl

# dump the conversation text of one session
jq -r 'select(.type=="user" or .type=="assistant")
       | "\(.type): \(.message.content
           | if type=="string" then .
             else (map(select(.type=="text").text) | join("")) end)"' \
   ~/.claude/projects/<encoded-cwd>/<uuid>.jsonl

# how much disk this is using
du -sh ~/.claude/projects
```

### Related but different

- **`~/.claude/history.jsonl`** — flat log of *only your typed prompts* across all projects.
  One line per prompt: `{"display": "...", "timestamp": ..., "project": "...", "sessionId": "..."}`.
  Great for "what did I ask about last week", useless for Claude's replies.

- **`~/.claude/sessions/<pid>.json`** — live state for **currently running processes only**.
  Small file per PID:

  ```json
  {
    "pid": 29167,
    "sessionId": "d497e6d9-afba-4746-a8b5-cb6e86a63532",
    "cwd": "/Users/lukaskellerstein/Projects/Github/lukaskellerstein/sandboxing-tutorial",
    "startedAt": 1786028856413,
    "version": "2.1.223",
    "kind": "interactive",
    "name": "sandboxing-tutorial-0c",
    "status": "shell"
  }
  ```

  Use it as the index: PID → `sessionId` + `cwd` → the transcript file in `projects/`.

---

## 2. Plugin Marketplaces

```
~/.claude/plugins/
  known_marketplaces.json        # index: name → source → install location → last fetch
  installed_plugins.json         # which plugins are enabled
  plugin-catalog-cache.json      # cached catalog of available plugins
  marketplaces/                  # ← the marketplaces pulled from GitHub
    anthropic-agent-skills/
    claude-plugins-official/
    huggingface-skills/
    remotion/
  cache/                         # installed plugin payloads (the code that runs)
    claude-plugins-official/
      clangd-lsp/
      code-review/
      plugin-dev/
  data/                          # per-plugin runtime data
    lsp-python-claude-my-marketplace/
    media-plugin-claude-my-marketplace/
```

Marketplaces are unpacked as **plain directory trees, not git clones** — running
`git remote -v` inside one fails. To refresh, use `/plugin marketplace update <name>`.

### `known_marketplaces.json`

The source of truth for where each marketplace came from:

```json
{
  "claude-plugins-official": {
    "source": { "source": "github", "repo": "anthropics/claude-plugins-official" },
    "installLocation": "/Users/<you>/.claude/plugins/marketplaces/claude-plugins-official",
    "lastUpdated": "2026-08-06T15:10:01.504Z"
  },
  "claude-my-marketplace": {
    "source": { "source": "directory", "path": "/Users/<you>/Projects/Github/<you>/claude-my-marketplace" },
    "installLocation": "/Users/<you>/Projects/Github/<you>/claude-my-marketplace",
    "lastUpdated": "2026-07-28T22:07:46.768Z"
  }
}
```

Two source kinds matter:

| `source.source` | Where it lives |
|-----------------|----------------|
| `github` | Downloaded into `~/.claude/plugins/marketplaces/<name>/` |
| `directory` | **Nothing is copied** — `installLocation` points straight at your local folder |

A locally-developed marketplace (see lesson `9_marketplace`) is a `directory` source, so
edits take effect in place with no re-fetch.

---

## Full `~/.claude` Map

```
~/.claude/
  CLAUDE.md                 # global instructions (often symlinked to a dotfiles repo)
  settings.json             # global settings
  history.jsonl             # every prompt you typed
  projects/                 # ← SESSION TRANSCRIPTS (one dir per cwd)
  sessions/                 # live state of running processes, keyed by PID
  plugins/                  # ← MARKETPLACES, plugin cache, plugin data
  plans/                    # saved plan-mode plans
  tasks/                    # background task / subagent state, keyed by session uuid
  jobs/                     # background job state
  file-history/             # pre-edit file snapshots, keyed by session uuid
  session-env/              # per-session environment, keyed by session uuid
  shell-snapshots/          # captured shell env used by the Bash tool
  telemetry/  daemon.log  cache/  backups/  ide/  chrome/  paste-cache/
```

Note that `projects/`, `tasks/`, `file-history/`, and `session-env/` are all keyed by the
same session UUID — that UUID is the join key across everything Claude Code writes.

## Housekeeping

Transcripts are never truncated automatically and grow large (900 MB+ is normal after a few
months of heavy use):

```bash
du -sh ~/.claude/projects ~/.claude/plugins/marketplaces ~/.claude/plugins/cache

# delete transcripts older than 90 days (check first!)
find ~/.claude/projects -name '*.jsonl' -mtime +90 -print
```
