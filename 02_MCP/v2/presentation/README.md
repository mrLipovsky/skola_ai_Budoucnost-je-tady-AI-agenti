# Lesson 2 — MCP · presentation

A 70-slide HTML deck for [`Version_3/02_MCP`](../../), about 2 hours with the code
stops. No build step and no dependencies — open `index.html` in a browser.

```bash
open index.html              # macOS
```

## Keys

| Key | Does |
|---|---|
| `→` `Space` `PgDn` | next step, then next slide (clickers work) |
| `←` `PgUp` | previous step / slide |
| `12` `Enter` | jump to slide 12 |
| `O` | overview of all slides, grouped by section |
| `N` | speaker notes (bottom drawer) |
| `P` | presenter window: notes, next slide, timer, ahead/behind the plan |
| `F` | fullscreen |
| `B` | black screen |
| `?` | help |

Slides animate in steps — the dots next to the slide number show how many steps
are left. Command lines on the code-stop slides copy to the clipboard on click.

## Structure (≈ 116 min)

| # | Section | Min | Code stops |
|---|---|---|---|
| 01 | Why MCP? | 15 | — theory only |
| 02 | MCP v1 → MCP v2 | 17 | 1 |
| 03 | MCP on the wire | 13 | 1 |
| 04 | Three Python APIs | 31 | 6 |
| 05 | FastMCP superpowers | 18 | 4 |
| 06 | Auth | 12 | 2 |
| 07 | Migration & wrap-up | 10 | — theory only |

## Code stops

After a topic is explained, a dark **“Now let’s look at the code”** slide says:
switch to the editor. It shows the folder to open, the folder tree, the files to
show in order, and the run command with real output (from a run on 2026-10-09).
Folders that hold only a README are theory, so they have no stop.

| # | After the slide | Folder (in `02_MCP/`) |
|---|---|---|
| 1 | The one-sentence version | `v1/1_STDIO/0_simplest_stdio` |
| 2 | Two transports | `v2/1_BASICS/1_transports` |
| 3 | Any client talks to any server | `v2/1_BASICS/0_three_server_apis` |
| 4 | The server object | `v2/1_BASICS/2_server` |
| 5 | When a tool fails | `v2/1_BASICS/3_tools` |
| 6 | Resources and URI templates | `v2/1_BASICS/4_resources` |
| 7 | Prompts | `v2/1_BASICS/5_prompts` |
| 8 | Context — and what is gone | `v2/1_BASICS/6_context` |
| 9 | Rebuild Tool Search by hand? | `v2/2_TRANSFORMS/1_tool_search` |
| 10 | Resources and prompts as tools | `v2/2_TRANSFORMS/2_resources_as_tools`, `3_prompts_as_tools` |
| 11 | Skills over MCP | `v2/3_SKILLS` |
| 12 | Component versioning | `v2/4_VERSIONING` |
| 13 | Authentication | `v2/5_AUTH/1_authentication` |
| 14 | Authorization: the code and the verdict | `v2/5_AUTH/2_authorization` |


## Files

| File | What |
|---|---|
| `index.html` | the slides and their speaker notes (`<aside class="notes">`) |
| `deck.css` | Version_3 house style (bg `#E5E8EC`, accent `#5B4FE0`, IBM Plex Mono + Open Sans) |
| `deck.js` | slide engine: steps, keys, notes, presenter window, overview |
| `widgets.js` | the interactive parts: N×M diagram, slider, lines-of-code chart, tool grid, auth switcher |

A code stop is a `<section class="slide demo stop">`; its look is the
“code stop” block in `deck.css`.

Colours are fixed per API across the deck: purple = FastMCP, teal = MCPServer,
orange = low-level Server.

## Editing

- A new slide is a `<section class="slide">` with an `<aside class="notes">`.
- `class="f"` reveals an element on the next step. `data-step="2"` shows it from
  step 2; `data-step="2-3"` only on steps 2–3.
- Code blocks: `<pre class="code" data-lang="py|json|http|bash|toml|text">`.
  `data-hl="3-4"` highlights lines; `data-lines="3-4@1-1 7@2"` lights lines per step.
- `index.html?audit` measures every slide at its last step and writes anything
  that leaves the safe area into `<pre id="audit">` at the end of the page.
- `index.html?final#12` opens slide 12 with all its steps shown.
