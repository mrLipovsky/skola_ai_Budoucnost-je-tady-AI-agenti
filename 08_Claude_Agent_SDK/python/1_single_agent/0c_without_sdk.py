#!/usr/bin/env python3
"""
Single Agent Example (c): Claude WITHOUT the Claude Agent SDK

The Claude Agent SDK is a thin wrapper around the `claude` CLI. This script
shows that you can drive the very same CLI with nothing but the Python
standard library (zero dependencies).

Three modes:

  terminal  - open a NEW terminal window and run `claude` there (macOS)
  inline    - run interactive `claude` inside THIS terminal
  print     - headless `claude -p`, read the streamed JSON in Python
              (this is what the SDK does under the hood)

Examples:

  python 0c_without_sdk.py terminal --prompt "Explain this folder" --model sonnet
  python 0c_without_sdk.py inline   --prompt "Hi" --model haiku --effort low
  python 0c_without_sdk.py print    --prompt "What is 2 + 2?" --model haiku
"""

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys


def build_claude_command(args: argparse.Namespace, headless: bool) -> list[str]:
    """Translate our Python arguments into `claude` CLI flags."""
    cmd = ["claude"]

    if headless:
        # -p = print mode (non-interactive). stream-json gives one JSON object
        # per line. stream-json in print mode needs --verbose.
        cmd += ["-p", "--output-format", "stream-json", "--verbose"]

    if args.model:
        cmd += ["--model", args.model]
    if args.effort:
        cmd += ["--effort", args.effort]
    if args.system_prompt:
        cmd += ["--append-system-prompt", args.system_prompt]
    if args.permission_mode:
        cmd += ["--permission-mode", args.permission_mode]
    if args.allowed_tools:
        cmd += ["--allowed-tools", args.allowed_tools]
    if args.max_budget_usd is not None and headless:
        cmd += ["--max-budget-usd", str(args.max_budget_usd)]

    # The prompt is a positional argument. "--" stops flag parsing, so a
    # prompt that starts with "-" is not read as a flag.
    if args.prompt:
        cmd += ["--", args.prompt]

    return cmd


# ---------------------------------------------------------------------------
# Mode 1: open a new terminal window
# ---------------------------------------------------------------------------
def run_in_new_terminal(cmd: list[str], cwd: str) -> None:
    """Open a new Terminal.app window and run the command in it (macOS)."""
    if sys.platform != "darwin":
        sys.exit("The 'terminal' mode uses AppleScript, so it works on macOS only.")

    shell_line = f"cd {shlex.quote(cwd)} && {shlex.join(cmd)}"

    # Escape for an AppleScript string literal: backslash first, then quotes.
    applescript_line = shell_line.replace("\\", "\\\\").replace('"', '\\"')
    script = (
        'tell application "Terminal"\n'
        f'    do script "{applescript_line}"\n'
        "    activate\n"
        "end tell"
    )

    print(f"Opening a new Terminal window with:\n  {shell_line}\n")
    subprocess.run(["osascript", "-e", script], check=True)


# ---------------------------------------------------------------------------
# Mode 2: interactive claude in this terminal
# ---------------------------------------------------------------------------
def run_inline(cmd: list[str], cwd: str) -> int:
    """Run interactive claude here. The child gets our stdin/stdout/stderr."""
    print(f"Running in this terminal:\n  {shlex.join(cmd)}\n")
    # No pipes: the child inherits the TTY, so the full Claude UI works.
    # Python waits until you quit claude (/exit or Ctrl-D).
    return subprocess.run(cmd, cwd=cwd).returncode


# ---------------------------------------------------------------------------
# Mode 3: headless, parse the JSON stream (what the SDK does)
# ---------------------------------------------------------------------------
def run_headless(cmd: list[str], cwd: str) -> int:
    """Run `claude -p` and handle each streamed JSON message in Python."""
    print(f"Running headless:\n  {shlex.join(cmd)}\n")

    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        stdin=subprocess.DEVNULL,  # no prompts for input in headless mode
        stdout=subprocess.PIPE,
        text=True,
        bufsize=1,  # line-buffered, so we see messages as they arrive
    )

    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            print(f"[raw] {line}")
            continue

        msg_type = message.get("type")

        if msg_type == "system" and message.get("subtype") == "init":
            print(f"[init] session={message.get('session_id')} "
                  f"model={message.get('model')}")

        elif msg_type == "assistant":
            for block in message.get("message", {}).get("content", []):
                if block.get("type") == "text":
                    print(f"Claude: {block['text']}")
                elif block.get("type") == "tool_use":
                    print(f"[tool_use] {block.get('name')} {json.dumps(block.get('input'))}")

        elif msg_type == "result":
            print("\n-----")
            print(f"Result:   {message.get('subtype')}")
            print(f"Turns:    {message.get('num_turns')}")
            print(f"Duration: {message.get('duration_ms')}ms")
            cost = message.get("total_cost_usd")
            if cost:
                print(f"Cost:     ${cost:.4f}")

    return proc.wait()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Start Claude Code from pure Python (no Agent SDK)."
    )
    parser.add_argument(
        "mode",
        choices=["terminal", "inline", "print"],
        help="terminal = new window, inline = this terminal, print = headless",
    )
    parser.add_argument("--prompt", help="First prompt to send to Claude")
    parser.add_argument("--model", help="Model alias or full name, e.g. sonnet, opus, haiku")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--system-prompt", help="Text appended to the default system prompt")
    parser.add_argument(
        "--permission-mode",
        choices=["acceptEdits", "auto", "bypassPermissions", "manual", "dontAsk", "plan"],
    )
    parser.add_argument("--allowed-tools", help='e.g. "Read Grep Bash(git *)"')
    parser.add_argument("--max-budget-usd", type=float, help="Spend limit (print mode only)")
    parser.add_argument("--cwd", default=os.getcwd(), help="Folder where claude runs")
    args = parser.parse_args()

    if shutil.which("claude") is None:
        sys.exit("The `claude` CLI is not on PATH. Install Claude Code first.")

    cwd = os.path.abspath(args.cwd)

    if args.mode == "terminal":
        run_in_new_terminal(build_claude_command(args, headless=False), cwd)
    elif args.mode == "inline":
        sys.exit(run_inline(build_claude_command(args, headless=False), cwd))
    else:
        if not args.prompt:
            sys.exit("The 'print' mode needs --prompt.")
        sys.exit(run_headless(build_claude_command(args, headless=True), cwd))


if __name__ == "__main__":
    main()
