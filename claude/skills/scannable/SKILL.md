---
name: scannable
description: Edit a draft meant for a teammate down to its word budget, keeping the reasoning and moving depth into `<details>`. Use when a post for a teammate is ready to publish, when the user asks to tighten a draft, and when another skill hands over a draft.
license: MIT
metadata:
  origin: https://github.com/zorn-rxv/dotfiles/issues/117
  decision: https://github.com/zorn-rxv/dotfiles/blob/main/docs/adr/0008-enforce-scannable-writing.md
  editor: Mike Zornek
---

# Scannable

A teammate skims a long post rather than reading it, so a post that runs long gets less of its content read, not more. Edit the draft until its visible words fit the **budget** for its kind. Depth moves into `<details>`, one click away, rather than being deleted. The global "Write to be scanned" rules govern each sentence. This skill governs the length.

## Budgets

Budgets count visible words only. Text inside `<details>` is free, except the `<summary>` line of a top-level block.

| Kind | Budget |
| --- | --- |
| PR body | 150 |
| Review summary | 40 |
| Inline review comment | 60 |
| Thread reply | 30 |
| Issue body | 200 |
| Discussion post | 250 |
| Asana card, Problem and Solution | 120 |

When no row fits the draft, use the closest kind, and say which one you used. Asana renders no `<details>`, so the card's budget covers its Problem and Solution sections, and depth goes in the sections below them. Measure those two sections alone.

## 1. Measure

Save the draft as a Markdown file, then measure it:

```
python3 ~/.claude/skills/scannable/scripts/measure.py <draft.md>
```

It prints the visible `words`, an estimated `reading` time, and the counts of `pictures`, `tables`, and `code blocks` outside `<details>`. The reading time is 150 words a minute plus a fixed cost for each picture, table, and code block. The script decides what is visible, so compare its `words` to the budget and do not count by eye.

## 2. Edit

Make these passes in order, and re-measure after each one. Stop cutting once the draft fits its budget, but always make the first pass, because a draft within its budget can still bury its lead.

1. **Lead with the outcome.** The first sentence says what happened, what you found, or what the reader must do.
2. **Move depth into `<details>`.** Evidence, logs, alternatives considered, step-by-step detail, and full tables go there, under a `<summary>` that names what is inside. Moving depth keeps it one click away, so prefer moving to deleting.
3. **Cut what changes nothing the reader does next.** This includes restated context the reader already has, narration of how you worked, hedges, and a closing summary of what came before it.
4. **Tighten each sentence** under the global rules: one idea, active voice, present tense.

Four things stay visible whatever the count, because a reader who never opens `<details>` still needs them:

- the outcome
- what the reader must do, if anything
- the reason behind a decision, usually the clause that starts "because"
- what could break, and for whom

GitHub renders Markdown inside `<details>` only with a blank line after the `<summary>` line and before `</details>`:

```markdown
<details>
<summary>Why the hook reads gh commands</summary>

The detail, in ordinary Markdown.

</details>
```

When the draft cannot fit its budget without hiding one of those four, stop cutting. Ask the user to approve the overage, with the count, the budget, and one line on what the extra words carry. The reason goes to the user, not into the post, because a note about length tells the reader nothing.

## 3. Report

Write the edited draft back to its file. Report its count against the budget and its reading time, such as `142 / 150 words, about 1m 7s to read`. Then list what moved into `<details>` and what you cut, one line each, so the user or the calling skill can restore something you got wrong.

The edit is done when the draft fits its budget, or the user has approved the overage, and the count you report comes from the last run of `measure.py`.
