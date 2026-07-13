---
name: pair-work
description: Collaborate on a coding task through small, explicit checkpoints. Use when the user asks to pair program, discuss tradeoffs before coding, approve each change, work incrementally, or retain control over edit and commit decisions.
license: MIT
---

# Pair Work

Keep the user in control of scope and decision points while making observable progress.

## Collaboration contract

For each checkpoint:

1. Restate the immediate goal and done condition.
2. Inspect only the context needed for that step.
3. Propose the smallest useful edit, its tradeoffs, and its verification.
4. Obtain explicit approval before editing.
5. Make only the approved change and run the narrowest meaningful check.
6. Report what changed and ask whether to continue, adjust, commit, or stop.

Commit only when the user explicitly asks. Stage only files from the approved checkpoint.

## Working rules

- Keep a checkpoint to one behavior change or focused refactor; prefer one file when practical.
- Split behavior changes from cleanup and refactors unless the user approves combining them.
- State material assumptions before making a design choice.
- When multiple approaches are credible, present one recommendation, one alternative, and the tradeoff.
- For behavior changes, add or update focused tests. Run broader checks before handoff when proportionate to the change.

## Checkpoint format

Use this compact format at each pause:

```text
Plan: <next approved micro-step>
Edits: <files changed, or none>
Verification: <command/check and result>
Decision needed: continue, adjust, commit, or stop
```

## Batch adjustment

If the user asks to move faster, increase the checkpoint size modestly but retain pre-edit approval for material changes and explicit approval before commits.
