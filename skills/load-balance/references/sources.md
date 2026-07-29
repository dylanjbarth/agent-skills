# Sources

`scripts/usage.py` is an independent implementation. It follows the same **read-only** patterns as these MIT projects:

| Project | What we adopted |
|---------|-----------------|
| [drogers0/aistat](https://github.com/drogers0/aistat) | Claude `api.anthropic.com/api/oauth/usage`; Codex `chatgpt.com/backend-api/wham/usage`; OAuth token locations; window labeling |
| [javaisbetterthanpython/cursor-usage](https://github.com/javaisbetterthanpython/cursor-usage) | Cursor session resolution ladder; `get-current-period-usage` / `usage-summary`; cycle limit field names |

We do **not** bundle or invoke those CLIs. Switching, multi-account stores, and Copilot are out of scope.
