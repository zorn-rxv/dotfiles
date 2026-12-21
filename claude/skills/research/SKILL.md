---
name: research
description: Research a question against high-trust primary sources and write up the findings. Use when the user wants a topic researched, docs or API facts gathered, or reading legwork delegated to a background agent.
license: MIT
metadata:
  forked-from: https://github.com/mattpocock/skills
  forked-skill: research
  forked-on: "2026-08-03"
  upstream-copyright: Copyright (c) 2026 Matt Pocock, MIT
  editor: Mike Zornek
---

Spin up a **background agent** to do the research, so you keep working while it reads. Run it in the current checkout, without worktree isolation. It writes one Markdown file, so it needs no isolation.

## Where the findings go

The work item the research is for decides where the agent writes:

- **A GitHub issue**, named as `#123`, `123`, or its URL: the findings become a comment on the issue, which the whole team reads. The agent drafts them in `~/Research/<repo>/<issue number>-<slug>.md`. `<repo>` is the repo's directory name, and the slug is a few kebab-case words from the issue's title. Write the draft for a teammate who reads the issue.
- **A QuestLog issue**, named as `QL-90`: the agent saves the findings in the issue's attachment folder, a subfolder named after the issue's file, and links them from the issue body. An issue that moved to GitHub is closed, and its Resolution links its GitHub issue. Research for that GitHub issue instead.
- **No issue:** the agent saves the findings where the repo already keeps such notes, matching the existing convention. If there is none, it puts them somewhere sensible and says where.

## The agent's job

1. Investigate the question against **primary sources** — official docs, source code, specs, first-party APIs — not a secondary write-up of them. Follow every claim back to the source that owns it.
2. Write the findings to a single Markdown file in the place above, citing each claim's source.

The job is done when the file exists and every claim in it cites its source.

## Posting findings to a GitHub issue

When the agent returns a draft for a GitHub issue:

1. Turn the draft into the comment. It opens with a short summary of the findings, and puts the full findings below it in a `<details>` block whose `<summary>` line is `Full findings`. Hand the draft to `scannable` as an issue or PR comment, so the summary and that line fit its budget.
2. Give the user the draft's path, and wait for their approval. They may edit the draft before they approve, so post the file as it stands then. When they edited it, hand it to `scannable` again, and show them what it changed. Then wait for their approval again, because the post must say only what they approved.
3. Post it with `gh issue comment <n> --body-file <draft>`, which prints the new comment's URL.
4. Once the URL prints, delete the draft and give the user the URL.

New findings on an issue go in a new comment. Edit a posted comment only to correct an error in it.
