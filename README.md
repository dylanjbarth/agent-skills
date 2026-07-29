# Agent Skills

Portable, reusable skills for coding agents that support the [Agent Skills specification](https://agentskills.io/specification).

## Install

Install `babysit` globally for Codex:

```bash
npx skills add DylanJBarth/agent-skills --skill babysit --global --agent codex
```

Install it for every agent detected by the Vercel Skills CLI:

```bash
npx skills add DylanJBarth/agent-skills --skill babysit --global --agent '*' --yes
```

List the skills available from this repository:

```bash
npx skills add DylanJBarth/agent-skills --list
```

## Included skills

- `babysit` — Monitor CI, deployments, long-running work, or another agent session in a continuous turn.
- `load-balance` — Compare Cursor, Codex, and Claude Code plan usage headroom and recommend a default.
- `agent-delegate` — Spawn or resume work on another coding agent CLI and capture session handles for monitoring.

## License

[MIT](LICENSE)
