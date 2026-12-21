# Enforce Scannable Writing

> **Extended by [ADR 0010](0010-budget-hook-fails-closed.md)** — the hook also denies a body it cannot read and broken `<details>` markup, and skips the budget for wayfinder posts.

Posts that teammates read get cut to a word budget by an editing pass, the `scannable` skill, and a PreToolUse hook catches over-budget GitHub posts that skip it. We chose enforcement over more guidance, because the guidance already existed: the global "Write to be scanned" rules and `pull-request`'s 250-word budget. A two-month audit of my own posts still found a median PR body of about 420 words, and no skill edited a draft before posting it.

## Decision Made

- Budgets count visible words only. Text inside `<details>` is free, so depth stays one click away instead of being cut.
- A post may go over budget only with my approval. The hook pauses for it rather than accepting an override from the model, because a model that can excuse itself is the guidance that already failed. The reason goes to a local log, not into the post, because a note about length tells the reader nothing.
- The hook is the backstop. Discussion posts and review summaries come from ad hoc sessions that no skill writes, so a skill handoff never reaches them.

## Consequences & Tradeoffs

We rejected tightening each skill's own guidance. It would be another copy of rules that already failed, and it would still miss posts that no skill writes. We also rejected a hard block with no override, because some posts, such as an incident write-up, earn their length. And we rejected an override the model grants itself, because it would override whenever a draft felt important, the same habit that produced the long posts.

The hook reads `gh` commands, so a post made another way, such as through a browser, goes unchecked. The epic is #116.
