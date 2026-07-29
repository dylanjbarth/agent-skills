---
name: agent-delegate
description: Spawn or resume work on Cursor CLI, Codex, or Claude Code from the current session, capture session identifiers for follow-up, and optionally monitor delegated sessions with babysit. Use when delegating a task to another coding agent, spawning a background CLI agent, resuming an external agent session, or cross-agent handoff.
license: MIT
---

# Agent delegate

Spawn or resume work on **Cursor**, **Codex**, or **Claude Code** via their CLIs. Capture session handles so the user (or `$babysit`) can monitor progress.

Independent of `$load-balance` — do not auto-run usage probes unless the user asks.

## Before spawning

Confirm:

1. **Target agent** — `cursor`, `codex`, or `claude`
2. **Prompt** — what the delegated agent should do
3. **Working directory** — default: current project root
4. **Sandbox / approval** — default conservative; only use force/yolo flags when the user explicitly opts in

## Invocation templates

Run from the chosen `cwd`. Substitute `PROMPT` and paths.

### Cursor

```bash
cursor agent -p --output-format text "PROMPT"
```

Background (when supported):

```bash
cursor agent --bg -p "PROMPT"
```

Resume:

```bash
cursor agent ls
cursor agent resume <chatId>
cursor agent --continue
```

### Codex

```bash
codex exec "PROMPT"
```

Resume:

```bash
codex resume --last "PROMPT"
codex resume <SESSION_ID> "PROMPT"
```

### Claude Code

Non-interactive:

```bash
claude -p "PROMPT"
```

Background:

```bash
claude --bg "PROMPT"
```

Resume:

```bash
claude --resume
claude --resume <session-id>
```

Set `--add-dir` when the task needs paths outside `cwd`.

## Handoff block

After spawning, report:

```text
Delegated: <agent>
Command: <exact command run>
Session: <id or resume hint, or "see stdout">
Monitor: <babysit check command, or none>
```

### Babysit checks (read-only)

When the user wants monitoring, use `$babysit` with a narrow check:

- **Codex** — inspect session list / resume picker output; avoid claiming completion without a status signal
- **Cursor** — `cursor agent ls` or resume metadata
- **Claude** — background agent status via `claude agents` when applicable

Do not poll with raw `sleep` in shell; use the host agent's native wait between checks.

## Safety

- Default to sandboxed / approval-on modes unless the user requests `--force`, `--yolo`, or `--dangerously-bypass-approvals`.
- Do not rotate credentials or switch accounts.
- Do not commit or push unless the delegated task and user explicitly require it.

## Example

```text
Use $agent-delegate to run this test fix on Codex in the background and babysit until it finishes.
```
