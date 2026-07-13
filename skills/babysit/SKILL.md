---
name: babysit
description: Keep a user-scoped task under observation in one continuous agent turn, waiting for a requested interval and running a specified read-only check after each wake. Use for babysitting CI, deployments, long-running commands, pull-request checks, another agent session, or any task that needs periodic status checks until a clear terminal condition, without creating external automation.
license: MIT
---

# Babysit

Run a foreground monitoring loop only. Do not create a cron job, scheduled workflow, background daemon, or external automation.

## Start

Establish these four facts before waiting:

1. The check to run at each wake; prefer a narrow, read-only command or connector call.
2. The requested interval.
3. The terminal conditions, including failure or timeout.
4. Any maximum elapsed time or number of checks. If omitted, continue until a terminal condition or user interruption.

Run the check once immediately unless the user explicitly asks to wait before the first check. Report the starting state and monitoring contract concisely.

## Monitor

Use the agent platform's native wait mechanism, keeping the turn active. If an interval exceeds one wait's supported maximum, chain waits. Do not substitute a long shell `sleep`.

After every completed interval:

1. Run the exact check.
2. Compare with the preceding result.
3. Stop and report immediately on success, failure, cancellation, a defined timeout, or an actionable change.
4. Otherwise, wait for the next interval and repeat.

Do not claim a build or session is complete from elapsed time alone. Inspect the live state. For CI, distinguish pending, passed, failed, cancelled, and unavailable.

## Efficient output

Keep wake reports compact: elapsed time, check number, current state, and only meaningful changes. Do not emit a message merely to say that nothing changed unless the user asks for heartbeats.

If the platform wakes early because the user sends a message, handle that message before resuming. If a tool or session expires, report the last observed state and provide the exact next check command or action.

## Examples

- "Use $babysit to check the PR's required CI checks every 10 minutes until they all pass or one fails; stop after 90 minutes."
- "Use $babysit to inspect the other agent session every 15 minutes until it completes, stops, or needs my input."
