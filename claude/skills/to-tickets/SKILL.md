---
name: to-tickets
description: Break a plan, spec, or conversation into tracer-bullet tickets that declare what blocks them, published as GitHub issues.
disable-model-invocation: true
license: MIT
metadata:
  forked-from: https://github.com/mattpocock/skills
  forked-skill: to-tickets
  forked-on: "2026-08-03"
  upstream-copyright: Copyright (c) 2026 Matt Pocock, MIT
  editor: Mike Zornek
---

# To Tickets

Break a plan, spec, or conversation into a set of **tickets** — tracer-bullet vertical slices, each declaring the tickets that **block** it.

Tickets are GitHub issues in the repo you are in. Never create an Asana card: only people create them, as the global Asana rule says.

## Process

### 1. Gather context

Work from whatever is already in the conversation context. The user may pass a reference as an argument:

- **A spec path:** read the file. A QuestLog issue file counts as one.
- **An Asana card URL:** read its full description and every comment, as the global Asana rule says.
- **A GitHub issue**, as `#123`, `123`, or its URL: read its body with `gh issue view <n>`, and every comment with `gh issue view <n> --comments`. It must belong to the repo you are in, so stop when a URL names another repo.

Decisions get made in comment threads, and a read of the description alone misses them.

### 2. Explore the codebase (optional)

If you have not already explored the codebase, do so to understand the current state of the code. Ticket titles and descriptions should use the project's glossary vocabulary, if it has a glossary — `docs/ubiquitous_language.md` or a root `UBIQUITOUS_LANGUAGE.md` — and respect any decisions in `docs/adr/` for the area you're touching.

Look for opportunities to prefactor the code to make the implementation easier. "Make the change easy, then make the easy change."

### 3. Draft vertical slices

Break the work into **tracer bullet** tickets.

<vertical-slice-rules>

- Each slice cuts a narrow but COMPLETE path through every layer (schema, API, UI, tests) — vertical, NOT a horizontal slice of one layer
- A completed slice is demoable or verifiable on its own
- Each slice is sized to fit in a single fresh context window
- Any prefactoring should be done first

</vertical-slice-rules>

Give each ticket its **blocking edges** — the other tickets that must complete before it can start. A ticket with no blockers can start immediately.

**Wide refactors are the exception to vertical slicing.** A **wide refactor** is one mechanical change — rename a column, retype a shared symbol — whose **blast radius** fans across the whole codebase, so a single edit breaks thousands of call sites at once and no vertical slice can land green. Don't force it into a tracer bullet; sequence it as **expand–contract**. First expand: add the new form beside the old so nothing breaks. Then migrate the call sites over in batches sized by blast radius (per package, per directory), each batch its own ticket blocked by the expand, keeping CI green batch to batch because the old form still exists. Finally contract: delete the old form once no caller remains, in a ticket blocked by every migrate batch. When even the batches can't stay green alone, keep the sequence but let them share an integration branch that all block a final integrate-and-verify ticket — green is promised only there.

### 4. Quiz the user

Present the proposed breakdown as a numbered list. For each ticket, show:

- **Title**: short descriptive name
- **Blocked by**: which other tickets (if any) must complete first
- **What it delivers**: the end-to-end behavior this ticket makes work

Ask the user:

- Does the granularity feel right? (too coarse / too fine)
- Are the blocking edges correct — does each ticket only depend on tickets that genuinely gate it?
- Should any tickets be merged or split further?

Iterate until the user approves the breakdown.

### 5. Fit each body to its budget

Write each approved ticket's body with the template below, and save each to its own file. When the source is an Asana card, each body's first line is `Asana card: <URL>`, alone. Hand each file to `scannable` as an issue body. Read its list of what it moved and cut, and restore anything it got wrong.

Show the user the edited bodies, and publish only on their go-ahead, because the issues are shared with the team. When they edit a file before they approve, hand it to `scannable` again, and show them what it changed. The issues must say only what they approved. When the source is an Asana card, first read the card with `get_task` and `opt_fields: html_notes`, because `get_task` leaves that field out by default and plain `notes` cannot show whether a Progress list exists. Then also show the lines you will add to its Progress list, with each ticket's title where its link will go, since the issues do not exist yet. When the card has no Progress list, say so, and show the heading and list you will add.

### 6. Publish the tickets

Publish the tickets in dependency order, blockers first, so each ticket can name blockers that already exist. Publish from the file, rather than an inline `--body`, which loses backticks in fish, silently:

```
gh issue create --title "<title>" --body-file <path> --parent <source> --blocked-by <numbers>
```

- `--parent` makes the ticket a sub-issue of the source. Pass it only when the source is a GitHub issue, as its bare number or its URL. A leading `#` starts a shell comment, which drops `--parent` and every flag after it.
- `--blocked-by` takes the ticket's blockers as comma-separated issue numbers. Leave it out for a ticket with no blockers.
- When `scannable` reported an overage for a body, end its command with a line `# overage: <the reason it gave>`. The budget hook then asks the user to approve the post. Without the line, the hook stops it.

GitHub shows a sub-issue's parent and an issue's blockers on the issue itself, so the body does not repeat them.

Read the edges back with `gh issue view <n> --json parent,blockedBy` on each new ticket, and confirm its parent and every blocker before moving on. When the plan blocks a ticket but GitHub records no dependency, the ticket looks wired and is not.

When the source is an Asana card, add each new issue to the card's Progress list, so the card shows how it is delivered. Read the card again the same way just before the write, because someone may have edited it since step 5. Add one list item per issue that links it, or, when the card has no Progress list, the heading and list you showed in step 5, at the top of its body. Escape `&`, `<`, and `>` in the item's text, because `html_notes` is XML. Write `html_notes` back with `update_tasks`. Change nothing else on the card, and nothing else in its markup, even markup that looks malformed. When `update_tasks` fails, you may correct only the markup you inserted. When it still fails, stop and tell the user, because editing the rest of the body silently changes what the client reads.

Give the user each new issue's number and URL.

Work the **frontier**: any ticket whose blockers are all complete. For a purely linear chain that means top to bottom.

Adding sub-issues is the only change to a parent issue; its body and status stay as they are.

<ticket-template>

## What to build

The end-to-end behavior this ticket makes work, from the user's perspective — not layer-by-layer implementation.

## Acceptance criteria

- [ ] Criterion 1
- [ ] Criterion 2

</ticket-template>

Avoid specific file paths or code snippets — they go stale fast. The one exception is a snippet that came out of a prototype and pins a decision down more precisely than prose can; the `prototype` skill's capture rules say how to carry one across.
