#!/usr/bin/env python3
"""Test every lesson in Version_3/2_MCP.

Runs each lesson's client script (client.py unless the lesson names another)
and asserts the OUTPUT contains what the lesson claims it does — not merely
that the process exited 0.

    python3 run_tests.py            # all lessons
    python3 run_tests.py --offline  # skip lessons needing network/Chromium
    python3 run_tests.py 1_BASICS   # only lessons whose path matches

Requires `uv`. Lessons that need a background server are started and stopped
automatically.
"""

from __future__ import annotations

import argparse
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).parent


@dataclass
class Lesson:
    path: str
    expect: list[str]
    port: int | None = None          # set if client needs a running server
    needs_network: bool = False      # npx download / Chromium
    forbid: list[str] = field(default_factory=lambda: ["Traceback", "ExceptionGroup"])
    client: str = "client.py"        # script + args to run and check
    server: str = "server.py"        # script + args started first when port is set

    @property
    def label(self) -> str:
        """The path, plus the scripts when a folder has more than one client."""
        if self.client == "client.py":
            return self.path
        label = f"{self.path} {self.client.split()[0]}"
        return f"{label} -> {self.server}" if self.port else label


def transports(api: str, http_port: int, app_port: int) -> list[Lesson]:
    """1.1: the same server reached over stdio, over HTTP, and mounted in Starlette."""
    path = f"1_BASICS/1_transports/{api}"
    common = ["tools: ['add', 'server_pid']", "add(2, 3) = 5"]
    http_url = f"http://127.0.0.1:{http_port}/mcp"
    app_url = f"http://127.0.0.1:{app_port}/api/mcp"
    return [
        Lesson(path, ["transport: stdio", *common, "same server process: False"],
               client="client_stdio.py"),
        Lesson(path, [f"transport: Streamable HTTP {http_url}", *common, "same server process: True"],
               client="client_http.py", server="server.py --http", port=http_port),
        Lesson(path, [f"transport: Streamable HTTP {app_url}", *common, "same server process: True"],
               client=f"client_http.py {app_url}", server="app.py", port=app_port),
    ]


LESSONS: list[Lesson] = [
    # ---------------- chapter 1 ----------------
    Lesson("1_BASICS/0_three_server_apis/1_fastmcp", ["tools: ['add']", "add(2, 3) = 5"]),
    Lesson("1_BASICS/0_three_server_apis/2_mcpserver", ["protocol: 2026-07-28", "add(2, 3) = 5", "structured: {'result': 5}"]),
    Lesson("1_BASICS/0_three_server_apis/3_lowlevel", ["protocol: 2026-07-28", "server: hello-lowlevel", "add(2, 3) = 5"]),
    *transports("1_fastmcp", 8001, 8004),
    *transports("2_mcpserver", 8002, 8005),
    *transports("3_lowlevel", 8003, 8006),
    Lesson("1_BASICS/2_server/1_fastmcp", ["name: library-fastmcp", "protocol: 2026-07-28", "ping -> pong"]),
    Lesson("1_BASICS/2_server/2_mcpserver", ["name: library-mcpserver", "version: 1.0.0", "ping -> pong"]),
    Lesson("1_BASICS/2_server/3_lowlevel", ["server: library-lowlevel", "ping -> pong"]),
    Lesson("1_BASICS/3_tools/1_fastmcp", ["readOnly=True", "Neuromancer", "is_error: True"]),
    Lesson("1_BASICS/3_tools/2_mcpserver", ["readOnly=True", "Neuromancer", "is_error: True"]),
    Lesson("1_BASICS/3_tools/3_lowlevel", ["readOnly=True", "Neuromancer", "is_error: True"]),
    Lesson("1_BASICS/4_resources/1_fastmcp", ["library://config", "library://books/{book_id}", "Snow Crash"]),
    Lesson("1_BASICS/4_resources/2_mcpserver", ["library://config", "ttl_ms:", "Snow Crash"]),
    Lesson("1_BASICS/4_resources/3_lowlevel", ["library://config", "library://books/{book_id}", "Snow Crash"]),
    Lesson("1_BASICS/5_prompts/1_fastmcp", ["review_book(title, tone)", "[user] Write a enthusiastic review"]),
    Lesson("1_BASICS/5_prompts/2_mcpserver", ["review_book(title, tone)", "[user] Write a enthusiastic review"]),
    Lesson("1_BASICS/5_prompts/3_lowlevel", ["review_book(title, tone)", "[user] Write a enthusiastic review"]),
    Lesson("1_BASICS/6_context/1_fastmcp", ["[log/info]", "[progress] 3.0/3.0", "indexed 3 books for City Library"]),
    Lesson("1_BASICS/6_context/2_mcpserver", ["[log/info]", "[progress] 3.0/3.0", "indexed 3 books for City Library"]),
    Lesson("1_BASICS/6_context/3_lowlevel", ["[progress] 3.0/3.0", "indexed 3 books"]),
    # ---------------- chapter 2 ----------------
    Lesson("2_TRANSFORMS/1_tool_search/1_fastmcp", ["WITHOUT tool search: 60 tools", "WITH tool search:    3 tools", "search_tools", "billing_create_invoice ran on 'ACME'"]),
    Lesson("2_TRANSFORMS/2_resources_as_tools/1_fastmcp", ["list_resources", "read_resource", "Neuromancer"]),
    Lesson("2_TRANSFORMS/3_prompts_as_tools/1_fastmcp", ["list_prompts", "get_prompt", "harsh review"]),
    # ---------------- chapter 3 / 4 ----------------
    Lesson("3_SKILLS/1_fastmcp", ["skill://book-review/SKILL.md", "skill://shelving/SKILL.md", "sha256:"]),
    Lesson("4_VERSIONING/1_fastmcp", ["tools exposed: ['shipping_quote']", "v1: 10.00 EUR", "v2: 18.00 EUR", "refused"]),
    # ---------------- chapter 5 ----------------
    Lesson("5_AUTH/1_authentication/1_fastmcp", ["subject=alice", "scopes=['read']", "refused"], port=8030),
    Lesson("5_AUTH/2_authorization/1_fastmcp", ["sees tools:     ['list_books']", "sees resources: ['library://secrets']", "catalogue purged"], port=8031),
    Lesson("5_AUTH/2_authorization/2_mcpserver", ["missing required scope: write", "catalogue purged"], port=8032),
    # ---------------- chapter 6 ----------------
    Lesson("6_MCP_V2_PROTOCOL/1_stateless_core/2_mcpserver", ["basket A: bsk_", "checked_out", "has expired or does not exist"], port=8010),
    Lesson("6_MCP_V2_PROTOCOL/2_discovery/3_lowlevel", ["supportedVersions: ['2026-07-28']", "negotiated: 2026-07-28", "echo -> hello"]),
    Lesson("6_MCP_V2_PROTOCOL/3_mrtr/2_mcpserver", ["[round 1] server asks:", "borrowed for 14 days"]),
    Lesson("6_MCP_V2_PROTOCOL/4_subscriptions/2_mcpserver", ["ResourcesListChanged", "ResourceUpdated", "ToolsListChanged"], port=8040),
    Lesson("6_MCP_V2_PROTOCOL/5_caching/2_mcpserver", ["ttl_ms=300000", "scope=public", "ping -> pong"]),
    Lesson("6_MCP_V2_PROTOCOL/6_tasks/2_mcpserver", ["advertised extensions:", "status=completed", "report with 3 pages"]),
    # ---------------- chapter 7 ----------------
    Lesson("7_STATEFUL_BROWSER/2_browser_server/2_mcpserver", ["browser A: brw_", "Alpha clicked", "Beta clicked", "has expired or does not exist"], port=8020, needs_network=True),
    Lesson("7_STATEFUL_BROWSER/3_real_playwright_mcp/2_mcpserver", ["negotiated protocol:", "browser_navigate", "handle-shaped arguments found:"], needs_network=True),
]


def wait_for_port(port: int, timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket() as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.3)
    return False


def start(cwd: Path, cmd: str) -> subprocess.Popen:
    """Start `uv run python <cmd>` in the background."""
    return subprocess.Popen(["uv", "run", "python", *cmd.split()],
                            cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop(server: subprocess.Popen) -> None:
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()


def run(lesson: Lesson) -> tuple[bool, str]:
    cwd = ROOT / lesson.path
    script = lesson.client.split()[0]
    if not (cwd / script).exists():
        return False, f"{script} missing"

    server = None
    try:
        if lesson.port:
            server = start(cwd, lesson.server)
            if not wait_for_port(lesson.port):
                return False, f"server never listened on :{lesson.port}"

        proc = subprocess.run(
            ["uv", "run", "python", *lesson.client.split()],
            cwd=cwd, capture_output=True, text=True, timeout=300,
        )
    except subprocess.TimeoutExpired:
        return False, "timed out"
    finally:
        if server:
            stop(server)

    out = proc.stdout + proc.stderr

    if proc.returncode != 0:
        return False, f"exit {proc.returncode}"
    for bad in lesson.forbid:
        if bad in out:
            return False, f"output contains {bad!r}"
    missing = [e for e in lesson.expect if e not in out]
    if missing:
        return False, f"missing from output: {missing}"
    return True, f"{len(lesson.expect)} assertions"


# --------------------------------------------------------------------------
# Extra checks: claims the README makes that no single client.py proves.
# --------------------------------------------------------------------------

INTEROP = '''
import asyncio, sys
from fastmcp import Client as FM
from mcp.client import Client as OFF
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

SERVERS = {"fastmcp": "server.py",
           "mcpserver": "../2_mcpserver/server.py",
           "lowlevel": "../3_lowlevel/server.py"}

def params(p): return StdioServerParameters(command=sys.executable, args=[p])

async def c_fm(p):
    async with FM(p) as c:
        return (await c.call_tool("add", {"a": 2, "b": 3})).content[0].text
async def c_off(p):
    async with OFF(stdio_client(params(p))) as c:
        return (await c.call_tool("add", {"a": 2, "b": 3})).content[0].text
async def c_sess(p):
    async with stdio_client(params(p)) as (r, w):
        async with ClientSession(r, w) as s:
            s.adopt(await s.discover())
            return (await s.call_tool("add", {"a": 2, "b": 3})).content[0].text
'''

HTTP_INTEROP = '''
import asyncio
from fastmcp import Client as FM
from mcp.client import Client as OFF
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

SERVERS = {"fastmcp": "http://127.0.0.1:8001/mcp",
           "mcpserver": "http://127.0.0.1:8002/mcp",
           "lowlevel": "http://127.0.0.1:8003/mcp"}

async def c_fm(url):
    async with FM(url) as c:
        return (await c.call_tool("add", {"a": 2, "b": 3})).content[0].text
async def c_off(url):
    async with OFF(url) as c:
        return (await c.call_tool("add", {"a": 2, "b": 3})).content[0].text
async def c_sess(url):
    async with streamable_http_client(url) as (r, w):
        async with ClientSession(r, w) as s:
            s.adopt(await s.discover())
            return (await s.call_tool("add", {"a": 2, "b": 3})).content[0].text
'''

INTEROP_MAIN = '''
async def main():
    ok = True
    for cn, fn in (("fastmcp.Client", c_fm), ("mcp.client.Client", c_off), ("ClientSession", c_sess)):
        for sn, path in SERVERS.items():
            try:
                v = (await fn(path)).strip()
                good = v == "5"
            except Exception as e:
                v, good = f"{type(e).__name__}", False
            ok &= good
            print(f"  {cn:20} -> {sn:10} {'OK' if good else 'FAIL:' + v}")
    print("INTEROP_ALL_PASS" if ok else "INTEROP_FAILED")

asyncio.run(main())
'''


def run_interop(cwd: Path, clients: str) -> tuple[bool, str]:
    script = cwd / "_interop_check.py"
    script.write_text(clients + INTEROP_MAIN)
    try:
        p = subprocess.run(["uv", "run", "python", "_interop_check.py"],
                           cwd=cwd, capture_output=True, text=True, timeout=300)
        out = p.stdout + p.stderr
        if "INTEROP_ALL_PASS" not in out:
            return False, "not all 9 combinations returned 5"
        return True, "9/9 client x server combinations"
    finally:
        script.unlink(missing_ok=True)


def check_interop() -> tuple[bool, str]:
    """All 3 clients x all 3 servers, over real stdio. README claims this."""
    return run_interop(ROOT / "1_BASICS/0_three_server_apis/1_fastmcp", INTEROP)


TRANSPORTS = ROOT / "1_BASICS/1_transports"
APIS = {"1_fastmcp": (8001, 8004), "2_mcpserver": (8002, 8005), "3_lowlevel": (8003, 8006)}


def check_http_interop() -> tuple[bool, str]:
    """All 3 clients x all 3 servers, over Streamable HTTP. 1.1 claims this."""
    servers = [start(TRANSPORTS / api, "server.py --http") for api in APIS]
    try:
        for http_port, _ in APIS.values():
            if not wait_for_port(http_port):
                return False, f"server never listened on :{http_port}"
        return run_interop(TRANSPORTS / "1_fastmcp", HTTP_INTEROP)
    finally:
        for server in servers:
            stop(server)


def check_mounted_route() -> tuple[bool, str]:
    """1.1 claims each app.py serves /healthz beside the mounted MCP endpoint."""
    for api, (_, app_port) in APIS.items():
        server = start(TRANSPORTS / api, "app.py")
        try:
            if not wait_for_port(app_port):
                return False, f"{api}: app never listened on :{app_port}"
            p = subprocess.run(["curl", "-s", "-m", "5", f"http://127.0.0.1:{app_port}/healthz"],
                               capture_output=True, text=True, timeout=30)
            if p.stdout.strip() != "ok":
                return False, f"{api}: /healthz returned {p.stdout.strip()!r}"
        finally:
            stop(server)
    return True, "/healthz -> ok in all 3 apps"


EXTRA = [("cross-client interop, stdio (1.0)", check_interop),
         ("cross-client interop, Streamable HTTP (1.1)", check_http_interop),
         ("mounted app serves /healthz (1.1)", check_mounted_route)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("filter", nargs="?", default="")
    ap.add_argument("--offline", action="store_true", help="skip lessons needing network/Chromium")
    args = ap.parse_args()

    selected = [
        x for x in LESSONS
        if args.filter in x.path and not (args.offline and x.needs_network)
    ]
    skipped = len(LESSONS) - len(selected)

    print(f"running {len(selected)} lessons" + (f" ({skipped} skipped)" if skipped else ""))
    print("-" * 90)

    failures = []
    for lesson in selected:
        ok, detail = run(lesson)
        mark = "PASS" if ok else "FAIL"
        print(f"{mark}  {lesson.label:68} {detail}")
        if not ok:
            failures.append((lesson.label, detail))

    if not args.filter:
        print("-" * 90)
        for label, fn in EXTRA:
            ok, detail = fn()
            print(f"{'PASS' if ok else 'FAIL'}  {label:68} {detail}")
            if not ok:
                failures.append((label, detail))

    print("-" * 90)
    total = len(selected) + (len(EXTRA) if not args.filter else 0)
    print(f"passed={total - len(failures)}  failed={len(failures)}  skipped={skipped}")
    if failures:
        print("\nfailures:")
        for path, detail in failures:
            print(f"  {path}: {detail}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
