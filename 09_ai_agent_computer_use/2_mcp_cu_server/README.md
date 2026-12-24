# 2 — The computer-use MCP server (2026-07-28)

The keyboard, the mouse and the screen of **one** desktop, published as MCP
tools. It runs *inside* the machine an agent is allowed to drive — the Windows
VM from [`../1_vm`](../1_vm/INSTALLATION_STEPS.md) — and the agents in `../4_*`
and `../5_*` talk to it over Streamable HTTP.

This is `Version_2/9_ai_agent_computer_use/mcp_cu_server` rebuilt on
`mcp==2.0.0` and the stateless protocol. The same tools plus two that were
missing (`mouse_position`, a plain key tap), with more comments and safety
code, in ~580 lines instead of ~800 — and the ~110 lines of hand-written JSON
schemas and the 50-branch dispatcher are simply gone.

## Run

```bash
uv sync
uv run python server.py                       # http://0.0.0.0:8000/mcp
```

Options:

| flag | what |
|---|---|
| `--dry-run` | log every action instead of performing it — **start here** |
| `--config config.json` | `failsafe`, `pause`, `rate_limit` (see `config.example.json`) |
| `--host` / `--port` | default `0.0.0.0:8000`, so a host machine can reach a VM |
| `--transport stdio` | for Claude Desktop / MCP Inspector over stdio |

Smoke test from a second terminal (read-only unless you pass `--act`):

```bash
uv run python client.py                     # discover, list, resource, screenshot
uv run python client.py --act               # also moves the mouse to the screen centre
uv run python client.py --url http://<vm-ip>:8000/mcp
```

This is the actual output against a `--dry-run` server on the macOS host
(inside the VM the `instructions` line says *Windows* and lists `Win+R`, and
`dry_run` is `false`):

```
server:      computer-use 0.2.0
protocol:    2026-07-28
instructions:
  Remote control of one desktop: keyboard, mouse and screen. Coordinates are screen pixels with (0, 0)
  top-left; get_screen_size tells you the bounds. The screen is the state — after every action, take a
  screenshot (or let your harness do it) and verify the effect before assuming success. This is a macOS
  desktop. Prefer keyboard shortcuts: Cmd+Space opens Spotlight — type an app name and press Enter ...

tools/list   ttl_ms=300000 scope=public
  [r] get_screen_size      Screen resolution in pixels. Every x/y you send must be inside it.
  [r] mouse_position       Where the mouse cursor is right now.
  [r] take_screenshot      Capture the screen (or a region) as a PNG image whose pixels map 1:1 to mouse coordinates.
  [r] locate_image         Find a template image on screen (OpenCV template matching, if installed).
  [W] keyboard_hotkey      Press a key combination (shortcut) and release it.
  [W] keyboard_type        Type text into whatever currently has keyboard focus.
  [W] keyboard_press       Tap a single key: press and release. Use this for Enter, Escape, Tab, arrows.
  [W] keyboard_hold        Press and HOLD a key until keyboard_release. Held keys are listed in desktop://info.
  ...
  [W] mouse_drag           Press the left button at (from_x, from_y), move to (to_x, to_y), release.

desktop://info -> {"platform": "Darwin", "platform_release": "25.5.0", "screen": {"width": 2056, "height": 1329}, "dry_run": true, "failsafe": true, "pause_seconds": 0.1, "rate_limit": {"max_actions_per_window": 100, "window_seconds": 60.0}, "held_keys": []}
get_screen_size -> {'width': 2056, 'height': 1329}
mouse_position  -> {'x': 306, 'y': -488}
take_screenshot -> image/png 2056x1329, 2,632,070 bytes -> screenshot.png
off-screen click -> is_error: True | Error executing tool mouse_click: (2556, 10) is off-screen; the screen is 2056x1329
mouse_move -> {'action': 'mouse_move', 'detail': 'to (1028, 664)'}
mouse_position -> {'x': 306, 'y': -488}
```

Read the last two lines together: `--act` asked for a move, the dry-run
server answered as if it had moved, and the cursor did not budge. That is
what `--dry-run` is for. (The negative `y` is a second monitor above the
main one; the server bounds-checks against the *primary* screen.) The
server log for the same run shows the Retina scaling at work:
`screenshot 4112x2658 -> scaled to 2056x1329`.

## What the server publishes

| kind | name | notes |
|---|---|---|
| tool `[r]` | `get_screen_size` | the coordinate space every other tool uses |
| tool `[r]` | `mouse_position` | **new** — Version_2's Plan-Execute agent called it, and it did not exist |
| tool `[r]` | `take_screenshot` | returns an MCP **`Image`** block; `scale_to_screen=True` (default) resizes HiDPI captures so image pixels *are* mouse coordinates |
| tool `[r]` | `locate_image` | template matching; `confidence=` needs `uv sync --extra locate` |
| tool `[W]` | `keyboard_hotkey`, `keyboard_type`, `keyboard_press` (tap), `keyboard_hold`, `keyboard_release` | `keyboard_press` **taps**; Version_2's `keyboard_press` meant *hold* and a local model called it for Enter — see the note in `server.py` |
| tool `[W]` | `mouse_click`, `mouse_double_click`, `mouse_right_click`, `mouse_move`, `mouse_scroll`, `mouse_drag` | |
| resource | `desktop://info` | platform, screen size, safety settings, held keys |
| instructions | — | served in `server/discover`: coordinate conventions + the **platform's keyboard shortcuts** |

`[r]` = `readOnlyHint`, `[W]` = `destructiveHint`, `openWorldHint`.

## What is 2026-07-28 about it

- **`MCPServer` + type hints.** The Version_2 server hand-wrote 13 JSON schemas
  and a 50-branch `if name == ...` dispatcher on the low-level `Server`. Here the
  schema *is* the signature; `Field(description=...)` is what the model reads.
- **Structured results.** Every mutating tool returns `Done(action, detail)`, a
  Pydantic model, so `structuredContent` is present on every call. Errors are
  not `{"success": false}` — they are `isError: true` with a legible message
  (`(2420, 10) is off-screen; the screen is 1920x1080`), and the model recovers.
- **Native image content.** `take_screenshot -> Image` puts a real
  `ImageContent` block on the wire. Version_2 hid base64 inside a JSON string.
- **No session, no handle.** Chapter 7 mints `browser_id` handles because a
  server may hold many browsers. This server holds exactly one desktop, so
  every call is complete on its own — the state is the screen, and you read it
  with a screenshot.
- **`instructions` do the platform-specific talking.** The server knows whether
  it is standing on Windows or macOS; it tells the client `Win+R` vs
  `Cmd+Space`. The agent code in `../4_*` and `../5_*` contains no OS names.
- **`ttlMs` on `tools/list`.** The catalogue is static, so it is served with a
  5-minute public cache hint — and `client.py` shows this is not decoration:
  the SDK re-fetches `tools/list` before validating a fresh Client's first
  result, and a shared `CacheConfig(store=...)` turns that into a hit. One tool
  call, one HTTP POST.

## Layout

```
server.py     the MCP surface: tools, resource, instructions, cache hints, main()
desktop.py    PyAutoGUI wrapped in guard rails: bounds, rate limit, failsafe, --dry-run
client.py     smoke test
```

## Safety

- **PyAutoGUI failsafe** is on: slam the mouse into a screen corner and the next
  action raises.
- **Bounds check** on every coordinate, against the live screen size.
- **Rate limit**: 100 actions / 60 s by default (`config.json`).
- **`--dry-run`** logs what an agent *would* do. Read-only tools (screenshot,
  screen size, cursor) still work in dry-run, so an agent can see the screen
  without being able to touch it. Run the whole agent against a dry-run server
  once before you let it loose.
- The server has **no authentication** — bind it to a VM's private network or a
  port-forward, never to a public interface. Chapter 5 of `../../2_MCP` shows
  how to put a token verifier in front of `MCPServer` if you need one.

## Platform notes

- **Windows (the VM):** nothing extra. Run in the VM's own console session, not
  over RDP-disconnected sessions (no desktop = no screenshots).
- **macOS:** the terminal running the server needs *Accessibility* (to type and
  click) and *Screen Recording* (to see) under System Settings → Privacy &
  Security. Without Screen Recording the screenshot is the wallpaper only.
  Retina captures are 2× the logical size; `scale_to_screen` handles it.
- **Linux:** X11 (`DISPLAY=:0`); Wayland does not let PyAutoGUI in.
