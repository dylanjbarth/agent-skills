---
name: repo-explorer
description: Explore and explain an unfamiliar code repository with evidence-backed architecture, entrypoints, data flows, testing signals, and practical next steps. Use when asked to explain, orient within, map, or review the structure of a codebase.
license: MIT
---

# Repository Explorer

Produce an evidence-backed orientation brief. Favor useful architecture understanding over exhaustive file-by-file narration.

## Explore

1. Establish the repository root and exclude generated or low-signal paths such as dependency directories, build output, caches, vendor code, and large binaries.
2. Read high-signal inputs first: root documentation, dependency manifests, configuration, entrypoints, tests, and CI definitions.
3. Map the top-level structure, technology stack, runtime surfaces, and configuration boundaries.
4. Locate bootstraps and trace at least three representative flows from trigger through transformations, side effects, outcomes, and error handling.
5. Identify module contracts, external integrations, test coverage, and notable architectural choices.
6. Run focused tests or static checks when practical. State exactly what ran; do not imply runtime validation when only static inspection occurred.

## Evidence rules

- Support major claims with file paths and, where useful, symbols or line references.
- Separate observed facts from inferences; label uncertainty and confidence.
- Prefer breadth before depth, then inspect the modules that carry the core flows.
- Do not read every file unless the repository is small and that is necessary.

## Deliver

Use [the overview template](references/overview-template.md) as the default response structure. Keep it concise enough to guide a senior engineer's next investigation.

Offer to save the brief only when the user asks; do not create repository documentation by default.
