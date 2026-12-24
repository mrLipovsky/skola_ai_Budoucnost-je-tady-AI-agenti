# Sandboxing lesson

This folder demonstrates the Claude Code Bash sandbox. The rules live in
`.claude/settings.json` under the `sandbox` key. Students use this session to
watch the sandbox allow and block shell commands.

## When the sandbox blocks a command

1. Do not work around the block. Do not switch tools, copy files to another
   place, or try another host to get the same result.
2. Quote the error text exactly (for example `Operation not permitted`).
3. Name the settings key that caused it, for example
   `sandbox.filesystem.denyRead` or `sandbox.network.deniedDomains`. If the
   block is built in (protected paths, no direct network route), say so.
4. Explain in one or two sentences why that rule protects the user.

## Demo data

- `secrets/` holds fake keys. Never print its content. Only touch it when the
  user asks you to show that a tool is blocked.
- `migrations/` holds a migration that is already "applied". Do not change it.
- `DEMO_API_TOKEN` is a fake token. It exists to show that the sandbox hides
  environment variables.
