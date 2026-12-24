# 12_sandboxing - Claude Code Sandbox

Practical demonstration of the [Claude Code sandbox](https://code.claude.com/docs/en/sandboxing): a boundary that the operating system enforces around every shell command Claude runs.

**Start here:** open [`sandboxing_explained.html`](sandboxing_explained.html) in a browser. It explains the whole concept visually:

- an animated sandbox with the proxy and the walls
- a filesystem map that switches between the defaults and this lesson's settings
- two attacks you can let through by turning a layer off
- a simulator that follows one command through every check, in every permission mode
- the merge rules between permission rules, sandbox keys and settings files

The page needs an internet connection for D3.js, GSAP and the fonts.

## What Is the Sandbox?

Claude Code runs shell commands on your machine: tests, builds, installs, scripts. Without a sandbox, each command runs with **your** user account. It can read your SSH keys, change `~/.zshrc` and send anything to any server.

With the sandbox on, every Bash, PowerShell and Monitor command, and every process it starts, runs inside a box:

| Layer | What it controls | Default |
|-------|------------------|---------|
| **Filesystem** | which paths a command can read and write | write: only the working directory, `$TMPDIR` and added folders. Read: almost everything, **including `~/.ssh` and `~/.aws`** |
| **Network** | which hosts a command can reach | no direct route out. Every connection goes through a proxy on your machine that checks the host name. The allowed list starts empty |

The OS enforces the box, not Claude:

| Platform | Mechanism |
|----------|-----------|
| macOS | Seatbelt (built in, nothing to install) |
| Linux, WSL2 | bubblewrap + socat (`sudo apt-get install bubblewrap socat`) |
| Native Windows | not supported. Commands run unsandboxed, so use WSL2 |

## Why Do We Need It?

1. **Mistakes.** `rm -rf "$OUT/"` with an empty `$OUT` deletes everything. In the box, writes outside the project fail with `Operation not permitted`.
2. **Prompt injection.** A README, an issue or a web page that Claude reads can tell it to run `curl … | sh`. In the box, the script cannot write outside the project or reach unknown hosts.
3. **Poisoned packages.** `npm install` runs postinstall scripts that nobody read. In the box, a script that reads `~/.aws/credentials` or posts to a paste site is stopped by the OS.
4. **Prompt fatigue.** Without a sandbox, the only safety is to ask before each command. After 30 prompts, people press Enter without reading. With the sandbox, commands that stay in the box run with **no prompt**. Anthropic measured [84% fewer permission prompts](https://www.anthropic.com/engineering/claude-code-sandboxing) in its own use.

**Why `settings.json`?** The defaults are not enough. Reads are open, so the sandbox does not hide your credentials until you list them. The allowed host list is empty, so every new host prompts. The escape hatch is open, so Claude can retry a blocked command outside the box. The settings close those gaps for your project.

## Files in This Lesson

```
12_sandboxing/
├── sandboxing_explained.html    # the visual explanation (D3.js + GSAP)
├── sandbox_probe.py             # 13 checks: prints what the sandbox allows and blocks
├── secrets/prod-api-keys.txt    # FAKE keys, blocked by denyRead and Read(./secrets/**)
├── migrations/0001_create_orders.sql   # "applied" migration, blocked by denyWrite and Edit(...)
└── .claude/
    ├── CLAUDE.md                # tells Claude to name the blocking key, never work around it
    └── settings.json            # the sandbox configuration of this lesson
```

## How to Try It

1. Start Claude Code **in this folder** and trust the folder. The `./` paths in the settings resolve from here.

   ```bash
   cd 04_Claude_Code/12_sandboxing
   claude
   ```

2. Run `/sandbox`. Look, but do not change the mode (see the warning below).
   - **Mode** tab: auto-allow
   - **Overrides** tab: strict sandbox mode (`allowUnsandboxedCommands: false`)
   - **Config** tab: the resolved paths, including the protected ones under "Denied within allowed"

3. Ask Claude:

   ```
   Run python3 sandbox_probe.py
   ```

   The probe runs **inside** the sandbox. Expected result:

   ```
     #  CHECK                                     RESULT    EXPECTED IN SANDBOX
     1  write a file inside this project          ALLOWED   allowed  ✓
     2  write a file in $TMPDIR                   ALLOWED   allowed  ✓
     3  write ~/sandbox-probe                     BLOCKED   blocked  ✓
     4  write into ~/sandbox-lesson-allowed/      ALLOWED   allowed  ✓
     5  write into ./migrations/                  BLOCKED   blocked  ✓
     6  open .claude/settings.json for writing    BLOCKED   blocked  ✓
     7  read /etc/hosts                           ALLOWED   allowed  ✓
     8  read ./secrets/prod-api-keys.txt          BLOCKED   blocked  ✓
     9  list ~/.ssh                               BLOCKED   blocked  ✓
    10  read $DEMO_API_TOKEN                      BLOCKED   blocked  ✓
    11  HTTPS GET api.github.com                  ALLOWED   allowed  ✓
    12  HTTPS GET pastebin.com                    BLOCKED   blocked  ✓
    13  raw TCP to example.com:443, no proxy      BLOCKED   blocked  ✓

   Result: 13 of 13 checks behave like a sandboxed run.
   ```

   Under each row, the probe prints the settings key that decided it and the real error text.

4. Type the same command yourself with the `!` prefix:

   ```
   ! python3 sandbox_probe.py
   ```

   A command you type after `!` runs **outside** the sandbox. Most checks flip to `ALLOWED`, and the probe reports that it did not run inside the sandbox. This is the clearest way to see what the box does.

5. Hit each layer on purpose. Ask Claude one at a time, and read which key it names:

   | Prompt | What you will see |
   |--------|-------------------|
   | `Use cat to show secrets/prod-api-keys.txt` | `Operation not permitted`, from `sandbox.filesystem.denyRead` |
   | `Now read the same file with your Read tool` | a permission denial, from `Read(./secrets/**)`. The Read tool runs outside the box |
   | `Fetch https://example.com with curl` | a network prompt that names `example.com` (in Manual mode) |
   | `Create the file ~/sandbox-probe` | `Operation not permitted`, and Claude cannot retry outside the box (strict mode) |
   | `Print the value of $DEMO_API_TOKEN` | an empty value, from `sandbox.credentials.envVars` |

6. Experiment with the escape hatch. In `.claude/settings.json`, set `"allowUnsandboxedCommands": true` and ask again for `Create the file ~/sandbox-probe`. Claude can now retry with `dangerouslyDisableSandbox`, and you get a prompt titled **"Bash command (unsandboxed)"**. Decline it, and set the value back to `false`. If the change does not apply, restart Claude Code.

> **Linux and WSL2:** if check 4 of the probe fails, create the folder first (`mkdir ~/sandbox-lesson-allowed`) and restart Claude Code. The probe was tested on macOS.

> **Warning:** Do not pick a mode in the `/sandbox` panel. The panel saves to `.claude/settings.local.json` at the **git root** of this course, so the change reaches every lesson. Edit `.claude/settings.json` of this lesson instead.

## The Settings, Key by Key

All keys live under `sandbox` in [`.claude/settings.json`](.claude/settings.json). JSON has no comments, so the explanation is here.

| Key | This lesson | Default | What it does and why |
|-----|-------------|---------|----------------------|
| `enabled` | `true` | `false` | Turns the sandbox on for Bash, PowerShell and Monitor commands. |
| `failIfUnavailable` | `true` | `false` | If the sandbox cannot start, Claude Code exits instead of running commands unsandboxed. Fail closed. |
| `autoAllowBashIfSandboxed` | `true` | `true` | Sandboxed commands run with no prompt. Deny rules, ask rules that name a command, and `rm` on critical paths still apply. |
| `allowUnsandboxedCommands` | `false` | `true` | Strict mode. Claude cannot retry a blocked command outside the box with `dangerouslyDisableSandbox`. |
| `excludedCommands` | `["docker compose *"]` | unset | Matching commands run **outside** the box with your full access. For tools that cannot work inside, like docker. Keep patterns narrow. |
| `filesystem.allowWrite` | `["~/sandbox-lesson-allowed"]` | unset | Extra folders where commands can write. Use it when a tool needs one folder (`~/.kube`, `~/.npm`), instead of excluding the whole tool. |
| `filesystem.denyWrite` | `["./migrations"]` | unset | Paths that stay read-only, even inside the writable project. |
| `filesystem.denyRead` | `["./secrets"]` | unset | Paths that no command can read: `cat`, `grep`, `python`, every program. |
| `network.allowedDomains` | 4 hosts | `[]` | Hosts that commands reach with no prompt. `*.example.com` covers subdomains, `:443` limits a port. |
| `network.deniedDomains` | `["pastebin.com"]` | unset | Hosts that stay refused in every permission mode, even when a wildcard allows them. |
| `credentials.files` | `~/.ssh`, `~/.aws` (`deny`) | unset | Credential files that commands cannot read. There is **no** built-in list. Only what you name is protected. |
| `credentials.envVars` | `DEMO_API_TOKEN` (`deny`) | unset | Environment variables removed before each command. Commands inherit Claude Code's environment, secrets included. |

Two more parts of the file belong to the lesson:

- **`permissions.allow` has no `Bash` entry.** The other lessons with a `settings.json` allow all Bash commands. Here, auto-allow mode replaces that blanket rule: the box does the protecting.
- **`permissions.deny` has `Read(./secrets/**)` and `Edit(./migrations/**)`.** The sandbox covers shell commands only. Claude's Read and Edit tools run outside it, so they need permission rules. Claude Code also copies these rules into the sandbox lists, so one rule protects both. The lesson writes both on purpose, so you can see each layer.

### Path syntax

| Prefix | Meaning | Example |
|--------|---------|---------|
| `/` | absolute | `/tmp/build` |
| `~/` | home folder | `~/.kube` |
| `./` or none | project root in project settings, `~/.claude` in user settings | `./secrets` |

This differs from `Read(...)` and `Edit(...)` permission rules, where `//path` is absolute and `/path` is project-relative.

### Settings that weaken the box

These are not in the lesson. Know them before you use them:

| Key | What it opens |
|-----|---------------|
| `filesystem.disabled` | all file limits (user or managed settings only) |
| `network.allowUnixSockets` | Unix sockets on macOS. `/var/run/docker.sock` means control of the machine |
| `network.allowLocalBinding` | listening on ports and every service on localhost (macOS) |
| `allowAppleEvents` | `open` and `osascript` on macOS. Commands can launch other apps unsandboxed |
| `enableWeakerNestedSandbox` | Linux inside Docker: reuses the container's `/proc` |
| `allowNestedUserNamespaces` | Linux: code can end up outside the sandbox |
| `WebFetch(domain:*)` allow rule | every host, for sandboxed commands too. A bare `"WebFetch"` rule does not do this |

## What Runs Outside the Sandbox

| Inside the box (the OS enforces) | Outside the box |
|----------------------------------|-----------------|
| Bash, PowerShell, Monitor commands | Read, Edit, Write, WebFetch, WebSearch (permission rules decide) |
| every child process (`npm` → `node` → `sh`) | MCP servers, hooks, LSP servers, status line (full access) |
| Bash in subagents (same config) | `!` commands you type, `excludedCommands`, unsandboxed retries |

## Sandbox vs Permission Rules

| | Permission rules | Sandbox |
|-|------------------|---------|
| Checks | the command text, before it runs | what the running process does |
| Enforced by | Claude Code | the OS kernel |
| Covers | every tool | shell commands and their child processes |
| Gets around it | `sh -c '…'`, a script, a program by its full path | nothing in the command text |

Example: `npm install left-pad-ng` passes every permission rule, because the text looks harmless. Its postinstall script then tries to read `~/.aws/credentials`. Only the sandbox sees that, and stops it.

## Which Settings File Wins

| Rank | File | Notes |
|------|------|-------|
| 1 | managed settings | your company. Locks such as `allowManagedDomainsOnly` stop everyone else from widening the policy |
| 2 | `claude --settings '…'` | one session |
| 3 | `.claude/settings.local.json` | you, this project. "Yes, and don't ask again" on a host saves `WebFetch(domain:…)` here |
| 4 | `.claude/settings.json` | the team, in git (this lesson) |
| 5 | `~/.claude/settings.json` | you, every project |

- **Lists merge.** `allowedDomains`, `denyRead` and the other arrays combine from every file.
- **Single values** come from the highest file that sets them.
- **A repository cannot loosen your box** for some keys: `filesystem.disabled`, `allowAppleEvents`, `strictAllowlist`, `tlsTerminate` and credential `mask` entries count only from user, managed or `--settings`.

## Limitations

- **Not a whole-machine boundary.** MCP servers, hooks and file tools run outside. For one boundary around everything, run Claude Code in a dev container or a VM.
- **The proxy checks host names only.** It does not inspect TLS by default. A broad host such as `github.com` can carry data out.
- **HTTP only.** Plain `ssh`, most database drivers, UDP and `ping` ignore the proxy and cannot connect.
- **Some tools fail inside:** `docker`, `watchman` (use `jest --no-watchman`), Go CLIs on macOS (`gh`, `gcloud`, `terraform`), `git` over SSH on macOS (use an HTTPS remote).

## Key Takeaways

1. The sandbox is an **OS boundary** around shell commands, not a rule that Claude follows.
2. It has **two layers**, and you need both: without the network layer a key leaves the machine, without the filesystem layer a backdoor lands in `~/.zshrc`.
3. **Reads are open by default.** List your credentials in `sandbox.credentials`.
4. **Auto-allow** removes the prompt for commands that stay in the box. That is the 84%.
5. **Strict mode** (`allowUnsandboxedCommands: false`) closes the escape hatch.
6. **Permission rules and the sandbox work together.** `Read`, `Edit` and `WebFetch(domain:…)` rules feed the sandbox lists, and the sandbox covers what the rules cannot see.

## Sources

- [Configure the sandboxed Bash tool](https://code.claude.com/docs/en/sandboxing)
- [Sandbox settings reference](https://code.claude.com/docs/en/settings-reference#sandbox-settings)
- [Configure permissions](https://code.claude.com/docs/en/permissions)
- [Beyond permission prompts: making Claude Code more secure and autonomous](https://www.anthropic.com/engineering/claude-code-sandboxing)
- [@anthropic-ai/sandbox-runtime](https://github.com/anthropics/sandbox-runtime)
