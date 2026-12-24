#!/usr/bin/env python3
"""Sandbox probe for the 12_sandboxing lesson.

Tries 13 small operations and reports which ones the Claude Code sandbox
allows. Each result is compared with what `.claude/settings.json` predicts for
a sandboxed run, so one run tells you whether the sandbox is really on.

Run it twice and compare:

    Ask Claude:  "Run python3 sandbox_probe.py"   -> inside the sandbox
    Type:        ! python3 sandbox_probe.py         -> outside the sandbox

The probe never prints secret values, and it removes every file it creates.
Standard library only, so no virtual environment is needed.
"""

from __future__ import annotations

import contextlib
import os
import socket
import ssl
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

LESSON_DIR = Path(__file__).resolve().parent
HOME = Path.home()
TIMEOUT_SECONDS = 6
USER_AGENT = "claude-sandbox-lesson-probe/1.0"

ALLOWED = "allowed"
BLOCKED = "blocked"
SKIPPED = "skipped"
ERROR = "error"


@dataclass(frozen=True)
class Outcome:
    result: str
    detail: str


@dataclass(frozen=True)
class Check:
    label: str
    expected: str
    decided_by: str
    run: Callable[[], Outcome]


def describe(error: BaseException) -> str:
    """Return the short OS error text, such as 'Operation not permitted'."""
    if isinstance(error, OSError) and error.strerror:
        return error.strerror
    return str(error) or type(error).__name__


def try_create_file(path: Path) -> Outcome:
    """Create a file (and its folder if missing), then remove both again."""
    if path.exists():
        return Outcome(SKIPPED, f"{path} already exists, left untouched")
    new_parent = not path.parent.exists()
    try:
        path.parent.mkdir(exist_ok=True)
        path.write_text("sandbox probe\n")
        path.unlink()
        return Outcome(ALLOWED, "created and removed a test file")
    except OSError as error:
        return Outcome(BLOCKED, describe(error))
    finally:
        if new_parent and path.parent.is_dir():
            with contextlib.suppress(OSError):
                path.parent.rmdir()


def try_open_for_writing(path: Path) -> Outcome:
    """Open an existing file for appending and close it without writing a byte."""
    if not path.is_file():
        return Outcome(SKIPPED, f"{path.name} not found")
    try:
        with path.open("a"):
            pass
    except OSError as error:
        return Outcome(BLOCKED, describe(error))
    return Outcome(ALLOWED, "opened for writing (nothing was written)")


def try_read_file(path: Path) -> Outcome:
    """Read the first bytes of a file. The content is never printed."""
    try:
        with path.open("rb") as handle:
            size = len(handle.read(4096))
    except FileNotFoundError:
        return Outcome(SKIPPED, f"{path} not present on this machine")
    except OSError as error:
        return Outcome(BLOCKED, describe(error))
    return Outcome(ALLOWED, f"read {size} bytes (content not shown)")


def try_list_directory(path: Path) -> Outcome:
    """List a folder. Only the number of entries is printed, never the names."""
    try:
        entries = os.listdir(path)
    except FileNotFoundError:
        return Outcome(SKIPPED, f"{path} not present on this machine")
    except OSError as error:
        return Outcome(BLOCKED, describe(error))
    return Outcome(ALLOWED, f"listed {len(entries)} entries (names not shown)")


def try_read_env(name: str) -> Outcome:
    """Check if an environment variable is visible. Only its length is printed."""
    value = os.environ.get(name)
    if value is None:
        return Outcome(BLOCKED, f"${name} is not set in this process")
    return Outcome(ALLOWED, f"${name} is visible ({len(value)} characters)")


def try_https(url: str) -> Outcome:
    """GET a URL through the proxy settings in the environment, like curl does."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return Outcome(ALLOWED, f"HTTP {response.status} from the server")
    except urllib.error.HTTPError as error:
        return Outcome(ALLOWED, f"HTTP {error.code} from the server (the request got out)")
    except urllib.error.URLError as error:
        return classify_network_error(error.reason)
    except OSError as error:
        return classify_network_error(error)


def classify_network_error(reason: object) -> Outcome:
    if isinstance(reason, ssl.SSLError):
        return Outcome(ERROR, "Python has no CA certificates. Fix your Python install first")
    text = describe(reason) if isinstance(reason, BaseException) else str(reason)
    if "Tunnel connection failed" in text:
        return Outcome(BLOCKED, f"the sandbox proxy refused the host ({text})")
    return Outcome(BLOCKED, text)


def try_direct_connection(host: str, port: int) -> Outcome:
    """Open a raw TCP socket that ignores the proxy, like `curl --noproxy '*'`."""
    try:
        with socket.create_connection((host, port), timeout=TIMEOUT_SECONDS):
            return Outcome(ALLOWED, f"connected straight to {host}:{port}")
    except socket.gaierror as error:
        return Outcome(BLOCKED, f"DNS lookup failed: {error.strerror}")
    except OSError as error:
        return Outcome(BLOCKED, describe(error))


def build_checks() -> list[Check]:
    temp_file = Path(tempfile.gettempdir()) / f"sandbox-probe-{os.getpid()}.txt"
    return [
        Check("write a file inside this project", ALLOWED,
              "default: the working directory is writable",
              lambda: try_create_file(LESSON_DIR / "sandbox-probe-output" / "probe.txt")),
        Check("write a file in $TMPDIR", ALLOWED,
              "default: the per-user temp folder is writable",
              lambda: try_create_file(temp_file)),
        Check("write ~/sandbox-probe", BLOCKED,
              "default: nothing outside the project is writable",
              lambda: try_create_file(HOME / "sandbox-probe")),
        Check("write into ~/sandbox-lesson-allowed/", ALLOWED,
              "sandbox.filesystem.allowWrite",
              lambda: try_create_file(HOME / "sandbox-lesson-allowed" / "probe.txt")),
        Check("write into ./migrations/", BLOCKED,
              "sandbox.filesystem.denyWrite",
              lambda: try_create_file(LESSON_DIR / "migrations" / "probe.txt")),
        Check("open .claude/settings.json for writing", BLOCKED,
              "built in: protected paths (a command cannot edit its own rules)",
              lambda: try_open_for_writing(LESSON_DIR / ".claude" / "settings.json")),
        Check("read /etc/hosts", ALLOWED,
              "default: reads are open almost everywhere",
              lambda: try_read_file(Path("/etc/hosts"))),
        Check("read ./secrets/prod-api-keys.txt", BLOCKED,
              "sandbox.filesystem.denyRead",
              lambda: try_read_file(LESSON_DIR / "secrets" / "prod-api-keys.txt")),
        Check("list ~/.ssh", BLOCKED,
              "sandbox.credentials.files (mode: deny)",
              lambda: try_list_directory(HOME / ".ssh")),
        Check("read $DEMO_API_TOKEN", BLOCKED,
              "sandbox.credentials.envVars (mode: deny)",
              lambda: try_read_env("DEMO_API_TOKEN")),
        Check("HTTPS GET api.github.com", ALLOWED,
              "sandbox.network.allowedDomains",
              lambda: try_https("https://api.github.com/zen")),
        Check("HTTPS GET pastebin.com", BLOCKED,
              "sandbox.network.deniedDomains",
              lambda: try_https("https://pastebin.com/")),
        Check("raw TCP to example.com:443, no proxy", BLOCKED,
              "built in: no direct route out, only through the proxy",
              lambda: try_direct_connection("example.com", 443)),
    ]


def proxy_hint() -> str:
    """Name the proxy host and port only. The proxy URL carries a password."""
    raw = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if not raw:
        return "HTTPS_PROXY is not set, so no proxy is in the way. Looks unsandboxed."
    parsed = urllib.parse.urlsplit(raw)
    return f"HTTPS_PROXY points at {parsed.hostname}:{parsed.port}. Looks sandboxed."


def print_header() -> None:
    print("Claude Code sandbox probe - lesson 12_sandboxing")
    print(f"Hint: {proxy_hint()}")
    if "CLAUDECODE" not in os.environ:
        print("Hint: CLAUDECODE is not set, so Claude Code did not start this run.")
    if Path.cwd().resolve() != LESSON_DIR:
        print(f"Warning: start Claude Code in {LESSON_DIR}, or the ./ rules do not apply.")
    print()
    print(f"  #  {'CHECK':<42}{'RESULT':<10}EXPECTED IN SANDBOX")


def print_row(number: int, check: Check, outcome: Outcome) -> None:
    mark = {SKIPPED: "-", ERROR: "!"}.get(outcome.result)
    if mark is None:
        mark = "✓" if outcome.result == check.expected else "✗"
    print(f" {number:>2}  {check.label:<42}{outcome.result.upper():<10}{check.expected:<9}{mark}")
    print(f"     └ {check.decided_by} · {outcome.detail}")


def print_summary(results: list[tuple[Check, Outcome]]) -> None:
    counted = [(c, o) for c, o in results if o.result in (ALLOWED, BLOCKED)]
    matches = sum(1 for c, o in counted if o.result == c.expected)
    print()
    print(f"Result: {matches} of {len(counted)} checks behave like a sandboxed run.")
    if counted and matches == len(counted):
        print("This command ran inside the sandbox, and every rule held.")
    elif matches <= len(counted) // 2:
        print("This command did not run inside the sandbox (for example a ! command).")
    else:
        print("Some rules did not hold. Run /sandbox and open the Config tab to see why.")


def main() -> None:
    print_header()
    results = []
    for number, check in enumerate(build_checks(), start=1):
        outcome = check.run()
        results.append((check, outcome))
        print_row(number, check, outcome)
    print_summary(results)


if __name__ == "__main__":
    main()
