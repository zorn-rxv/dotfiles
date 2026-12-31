---
name: pull-request
description: Tell the story of a change in its pull request — the problem, the fix, and what the reviewer must decide — then open it. Use when a change is ready for a PR, when an existing PR body needs rewriting, and when another skill needs a PR opened.
license: MIT
metadata:
  origin: https://github.com/zorn/dotfiles/issues/28
  research: https://github.com/zorn/dotfiles/blob/main/docs/research/pr-writing-skill.md
  editor: Mike Zornek
---

# Pull Request

A PR body has one reader: someone without your context, who will skim anything long. **Tell the story**: what was wrong, what you did about it, and what they must decide. Its visible words fit the PR body budget in `scannable`. Depth goes in `<details>`, where only the `<summary>` line counts.

## 1. Read the change and name its flavor

`git diff main...HEAD` for the change. For the Asana card behind it, read the description and every comment, as the global Asana rule says. Decisions get made in comment threads, and a read of the description alone misses them. For a QuestLog issue, read the issue file you were given. For a GitHub issue, read its body with `gh issue view <n>` and every comment with `gh issue view <n> --comments`.

Three flavors, told apart by what the reviewer cannot get from the diff alone:

- **Behavior change**: the software now does something different. The reviewer needs to *see* it behave, so this flavor carries a demo path, and a picture when the change is visible.
- **Artifact**: the change commits a document, such as research, an ADR, a spec, or a prototype. The artifact *is* the diff, so reading it is the review. The Solution gives the headline of each finding and the decision it changes, not the findings themselves.
- **Mechanical**: dependency bumps, generated output, sweeping renames. The reviewer needs the verification evidence and whatever you did by hand against the pattern. This flavor has no real problem to state, so it skips the Problem and Solution headings.

Name the flavor before drafting. It decides which of the steps below apply.

## 2. Tell the story

The body has these parts, in this order. In a mechanical PR, one or two sentences under no heading take the place of parts 1 and 2. They say what changed, link the PR it follows from, if any, and say what it leaves for later. Follow them with a short list of what you did by hand against the pattern, if anything, citing `path:line` for each.

1. **`## Problem`**, right after the line that names the work item. This section says what happens today and who it hurts, in terms a reader who has not opened the work item can follow. For a new feature, the problem is what people cannot do today.
2. **`## Solution`**. This section says what changes and why this approach fits the problem. Cite `path:line` for anything the reviewer would otherwise go hunting for, and link it when the file lives in this repo. An alternative you considered gets a headline and a link to where it was argued. Further detail goes in `<details>` blocks here. End the section with a link to the PR this one follows from, if any, and what it leaves for later.
3. **Risk**, as a `<details>` block whose `<summary>` line starts `Risk:`. It says what could break, for whom, and whether a revert undoes it, or it says that nothing can break. Inside goes how to undo it and what did *not* change. The summary line stays visible, so a reviewer who opens nothing still knows how hard to look.
4. **How I verified**, as a `<details>` block whose `<summary>` line starts `How I verified:` and gives the result, such as "the suite passes, 327 tests". Inside goes the evidence and, for a behavior change, the demo path. A runtime transcript belongs here when the change's value is a return shape or an edge case that reads better as a session than as a test name. Compose it from `mix run -e` output against seeded fixtures. Piping into `iex -S mix` prints each result with its input missing, so that transcript misrepresents what was typed.
5. **`Worth a reviewer's attention`**, only when the reviewer must decide something: a skipped lint rule, a deviation from what the task specified, a trade-off you picked a side on. At most three items, one line each. Leave the section out when nothing needs a decision.

The `Risk:` and `How I verified:` labels are the same in every PR, so a reader knows where to look. Write them in this form:

```markdown
<details>
<summary>Risk: a revert won't undo this, because the migration drops `legacy_notes` for every account.</summary>

How to restore the column from the nightly backup, and what did not change.

</details>
```

## 3. Show it working

Add one picture only when visible behavior changes: a screenshot of the new state. Describe the old state in a sentence. When the change is an interaction rather than a state, such as a drag or a multi-step flow, the one picture is a screen recording instead. Save it as mp4, mov, or webm, and put the bare reference on a paragraph of its own, `![](<scratch>/demo.mp4)`, which GitHub renders as an inline player. Video takes no alt text, so say what it shows in the sentence above it.

**The demo path** goes in `How I verified`. Take the port from the project's config and the route from the router's own generated list (`mix phx.routes` in a Phoenix app) rather than reading the router by eye, then say what to click. Where the repo already documents how to inspect a running app, link that document rather than restating it.

**Capture the screenshot** with browser automation against the running app, and reference it in the body by its absolute path. `gh` resolves a relative path from the directory it runs in, not the body file's, so a relative reference breaks as soon as the two differ. Step 5 uploads it with `gh --attach`, which rewrites the reference in place and keeps its position and alt text. The flag needs `gh` 2.99.0 or later, so check `gh --version` before capturing anything. If the app renders differently across clients, say which one you captured. [reference/images.md](reference/images.md) covers what the upload does, the size limits, the two forms that silently fail, and the theme-aware light/dark pair that `--attach` cannot serve.

## 4. Fit the budget

Save the body to a file, and hand it to `scannable` as a PR body. It edits the file in place, down to the budget. Then read its list of what it moved and cut, and restore anything it got wrong. After a restore, hand the file to `scannable` again. The pass is done when `scannable` reports the body within its budget, or reports an overage with its reason, which step 5 carries.

## 5. Check, then open

Mechanical checks, no judgment in any of them:

- **Title is a Conventional Commit.** When a workflow in `.github/workflows/` runs `amannn/action-semantic-pull-request`, the title must match its `types` list and `subjectPattern`; read them from that workflow, because the repo's lint wins. With no such workflow, still write `type: subject`, with a type from `fix`, `feat`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, or `revert`, a scope in parentheses only when it helps, and a subject that starts lowercase, such as `docs: add a first pass at a ubiquitous language glossary`. Recent PR titles do not decide the format, so a repo with plain-sentence history still gets a Conventional Commits title.
- **Work item named on the first line** — alone, in the form for its tracker:
  - **An Asana card:** the card URL.
  - **A QuestLog issue:** the issue's ID, such as `QL-90`, as plain text. It has no link to give, because the QuestLog repo is private.
  - **A GitHub issue:** `Closes #123` when the PR finishes the issue. GitHub then lists the PR on the issue and closes the issue when the PR merges. Write `Part of #123` instead when the issue stays open for more PRs. `Part of #123` only mentions the issue, so the PR shows in the issue's timeline but not in its Development sidebar.
- **Paragraphs are single unwrapped lines.**
- **Every local image or video path in the body is absolute and gets an `--attach` for the same file.** An unmatched reference ships as a broken image, and `gh` still exits 0.

Open it as a **draft**, always. A draft says the PR is not yet asking for review, which leaves the user room to tinker before peers are pulled in. Marking it ready with `gh pr ready` is the user's call.

Open it with the body file `scannable` edited, rather than an inline `--body`, which loses backticks in fish, silently. Add one `--attach` per referenced file. Rewriting an existing PR's body takes the same flags on `gh pr edit <n>`, after the new body passes step 4:

```
gh pr create --draft --title "<title>" --body-file <path> --attach <scratch>/after.png
```

When step 4 ended with an overage, end the command with a line `# overage: <the reason scannable gave>`. The budget hook then asks the user to approve the post. Without the line, the hook stops it.

A failed attachment still creates the PR and prints its URL, but `gh` exits non-zero. Recover with `gh pr edit <n> --body-file <path>` and every `--attach` again, since the original body file still holds the local paths.

When `gh pr create` has made a new PR for a QuestLog issue, add its number to that issue's `prs` list now, while the number is at hand, with `elixir ~/QuestLog/ql.exs pr <ID> <number>`. This holds after a failed attachment too, once the recovery is done. Skip it when you only rewrote an existing PR's body, or when `prs` already lists the number. Then commit and push QuestLog with `ql.exs sync`, as the global QuestLog rule says. A GitHub issue needs neither step, because the `Closes #123` or `Part of #123` line links the issue and the PR.

Report the PR as a draft, and say that `gh pr ready <n>` asks for peer review once the user is happy with it. Reviews come from people after that, so the work is not finished when the draft exists. `implement` step 6 owns the review loop and its script.
