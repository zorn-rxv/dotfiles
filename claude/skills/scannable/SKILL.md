---
name: scannable
description: Edit a draft meant for a teammate down to its word budget. Use when a post for a teammate is ready to publish, when the user asks to tighten a draft, and when another skill hands over a draft.
license: MIT
metadata:
  origin: https://github.com/zorn-rxv/dotfiles/issues/117
  decision: https://github.com/zorn-rxv/dotfiles/blob/main/docs/adr/0008-enforce-scannable-writing.md
  editor: Mike Zornek
---

# Scannable

Edit the draft until its visible words fit the **budget** for its kind. The global "Write to be scanned" rules govern each sentence. This skill governs the length.

## Budgets

Budgets count visible words only. Text inside `<details>` is free, except the `<summary>` line of a top-level block.

| Kind | Budget |
| --- | --- |
| PR body | 200 |
| Review summary | 40 |
| Inline review comment | 60 |
| Thread reply | 30 |
| Issue body | 200 |
| Issue or PR comment | 100 |
| Discussion post | 250 |
| Asana card, Problem and Solution | 120 |

When no row fits a post for a teammate, use the closest kind, and say which one you used. A chat reply to the user, research written for other agents, a full spec, and a wayfinder post have no budget, so leave their length alone. Asana renders no `<details>`, so the card's budget covers its Problem and Solution sections, and depth goes in the sections below them. For a card, read each `<details>` in this skill as the sections below Problem and Solution. Measure Problem and Solution alone.

## 1. Measure

Save the draft as a Markdown file. Keep a copy of it as it arrived, the original, for the fact check before you report. Then measure the draft:

```
python3 ~/.claude/skills/scannable/scripts/measure.py <draft.md>
```

The script decides what is visible, so take the count from its `words` line and compare that to the budget.

A `warning:` line means the `<details>` markup is broken. An unclosed block hides everything after it on GitHub. The count leaves that text out too, so it looks fine while the post is broken. Fix the markup and measure again whenever a run prints one. The budget hook stops a `gh` post with broken markup, and no overage reason lets it through.

## 2. Edit

Make these passes in order, and re-measure after each one. Always make the first pass, because a draft within its budget can still bury its lead. After it, stop at the first pass that brings the draft within its budget.

1. **Lead with the outcome.** The first sentence says what happened, what you found, or what the reader must do. A PR body with a `## Problem` section opens with the problem instead, because its title already states the outcome.
2. **Move depth into `<details>`.** Evidence, logs, alternatives considered, step-by-step detail, and full tables go there, under a `<summary>` that names what is inside. Moving depth keeps it one click away. GitHub renders Markdown inside `<details>` only with a blank line after the `<summary>` line and before `</details>`:

   ```markdown
   <details>
   <summary>Why the hook reads gh commands</summary>

   The detail, in ordinary Markdown.

   </details>
   ```

3. **Cut words that carry no fact.** This means a restatement of a fact the draft keeps elsewhere, narration of how you worked, filler softeners such as "basically" or "really", and a closing summary of what came before it. A word that states uncertainty, such as "likely", is a qualifier, and a caveat names a condition, so both carry a fact. Each stays with the claim it qualifies, visible or in `<details>` together. A fact you would cut goes into `<details>` instead, even a small one such as a number, a link, or a caveat. Moving it costs no visible words. Only the person who wrote the draft knows which fact a reader will need.
4. **Tighten each sentence** under the global rules: one idea, active voice, present tense. Tightening changes the words, not the claim. Keep every condition, option, and qualifier, and keep a request phrased as a request. A sentence that cannot get shorter without changing its claim moves into `<details>` whole, unless it carries one of the five things below that stay visible. Move one such sentence at a time, and stop once the draft fits.

Five things stay visible whatever the count, because a reader who never opens `<details>` still needs them:

- the outcome
- what the reader must do, if anything
- the reason behind a decision, usually the clause that starts "because"
- what could break, and for whom
- the problem, in a PR body that states one: what happens today, and who it hurts

All five apply inside a list too: keep each item that carries one visible, or state what those items carry in visible text. A release's change list, for example, can hold items that change what users see or do, and each of those is what could break, and for whom. Before you move such a list into `<details>`, write that text. It names each such change and who it affects, and it states each action or reason in full.

When the draft cannot fit its budget without hiding one of those five, stop editing, and write one line on what the extra words carry. That line is the overage reason. It goes to the user, not into the post, because a note about length tells the reader nothing.

A post made with `gh` gets its approval from a hook. The hook stops any `gh` post over its budget, and any `gh` post whose body it cannot read, such as a body file named through a shell variable. Name the body file by a literal path, so the hook can measure it. End the `gh` command with a line `# overage: <the overage reason>`, and the hook shows the user a permission prompt with the count, the budget, and that line. A body the hook cannot read takes the same line, and its prompt shows no count. A shell comment never reaches the post. Do not also ask in chat, because the prompt is the approval. For any other post, ask the user to approve the overage, with the count, the budget, and the overage reason.

## 3. Report

Before you report, read the original against the draft, one sentence at a time. Each fact in the original must still be in the draft, visible or inside `<details>`, and say what it said before. Restore a changed fact to its original claim. Put a missing fact back where it was when the draft has room, and otherwise into `<details>`, unless it is one of the five things that stay visible. Then re-measure, and when the draft is over budget again, return to the Edit passes.

Write the draft back to its file. Report its count against the budget and its reading time, such as `142 / 200 words, about 1m 7s to read`. When the draft stopped over budget, also report the overage reason, so the skill that posts it can put the reason on its `gh` command. Then list what moved into `<details>` and what you cut, one line each, so the user or the calling skill can restore something you got wrong.

The edit is done when three things hold. The draft fits its budget, or you reported the overage reason. Every fact in the original is still in the draft and says what it said before. And the count you report comes from the last run of `measure.py`, and that run printed no warning.
