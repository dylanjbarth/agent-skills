# Output contract

`scripts/usage.py` prints one JSON object to stdout. Agents should parse this structure and render the column-A table defined in `SKILL.md`.

## Top-level fields

| Field | Type | Description |
|-------|------|-------------|
| `checked_at` | string | ISO-8601 UTC timestamp when probes finished |
| `agents` | array | One entry per CLI (cursor, codex, claude) |
| `recommended` | string or null | Agent name with lowest comparable `used_percent`, or null when every probe is unknown |

## Per-agent fields

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | `cursor`, `codex`, or `claude` |
| `auth` | string | `ok` or `missing` |
| `primary_window` | string or null | Key of the primary limit (e.g. `five_hour`, `composer_auto`) |
| `used_percent` | number or null | Used % for the primary limit |
| `resets_at` | string or null | ISO-8601 UTC reset for the primary limit |
| `status` | string | `ok` when usage was read; `unknown` otherwise |
| `error` | string or null | Actionable failure |
| `limits` | array | Ordered limit rows — preferred source for rendering |
| `windows` | object | Map of limit keys to the same fields (backward compatible) |

## Per-limit fields (`limits[]`)

| Field | Type | Description |
|-------|------|-------------|
| `key` | string | Stable id (e.g. `seven_day_fable`, `code_review_seven_day`) |
| `label` | string | Human label for the table |
| `used_percent` | number | Used % for this window |
| `resets_at` | string or null | ISO-8601 UTC reset when known |
| `kind` | string | Optional — `weekly_scoped`, `rate_limit`, `cycle_bucket`, etc. |
| `severity` | string | Optional — Claude warning levels |
| `active` | boolean | Optional — Claude active window flag |
| `model` | string | Optional — scoped model name (e.g. `Fable`) |
| `source` | string | Optional — which API field produced the row |

### Claude

- Top-level OAuth windows: `five_hour`, `seven_day`, `seven_day_sonnet`, etc.
- `limits` array: `weekly_scoped` model windows (e.g. `seven_day_fable`), plus `session` / `weekly_all` when not duplicated.

### Codex

- `rate_limit` primary/secondary windows (labeled by duration: 5h, 7d, 30d).
- `code_review_rate_limit` when present (`code_review_seven_day`, etc.).
- `additional_rate_limits` entries when present.

### Cursor

- Cycle buckets: `composer_auto`, `other_models`.
- Optional `included_spend` when plan reports spend vs cap.

## Ranking

1. For each agent with `status: ok`, ranking score = minimum `used_percent` across `limits`.
2. Ignore agents with no limits.
3. `recommended` is the agent with the lowest ranking score.

Comparable windows are not normalized across vendors (5h vs billing cycle). Ranking is a heuristic for headroom, not a guarantee of quota compatibility.

## Break policy

These probes call **undocumented** vendor endpoints. When a provider changes its API:

1. Surface `status: unknown` and a clear `error` — never invent percentages.
2. Update parsers in `scripts/usage.py` and add/adjust JSON fixtures under `tests/fixtures/`.
3. Document the change in the skill changelog or commit message.

## Runtime requirements

- Python 3.9+
- Network access to `api.anthropic.com`, `chatgpt.com`, `cursor.com`
- Existing logins: Cursor web session, `codex login`, `claude /login`

## Sources

Implementation inspired by:

- [aistat](https://github.com/drogers0/aistat) (MIT) — Claude/Codex OAuth usage endpoints
- [cursor-usage](https://github.com/javaisbetterthanpython/cursor-usage) (MIT) — Cursor session resolution and dashboard API

See [sources.md](sources.md).
