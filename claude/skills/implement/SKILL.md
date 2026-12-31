---
name: implement
description: Build an Asana card, QuestLog issue, or GitHub issue end to end — branch, TDD, review, PR, and the review feedback loop.
argument-hint: "Asana card URL, GitHub issue number or URL, QuestLog ID, or a spec path"
license: MIT
disable-model-invocation: true
metadata:
  forked-from: https://github.com/mattpocock/skills
  forked-skill: implement
  forked-on: "2026-08-03"
  upstream-copyright: Copyright (c) 2026 Matt Pocock, MIT
  editor: Mike Zornek
  note: substantially rewritten — upstream was five lines with no branch, PR, or review-response steps
---

Take a piece of work from an Asana card, a QuestLog issue, or a GitHub issue to a pull request with its review threads answered. The steps are ordered and each has a bar to clear; do not run ahead of them.

## 1. Read the work

The argument is an Asana card URL, a QuestLog ID, a GitHub issue, or a path to a spec. Work is moving from QuestLog to GitHub Issues in batches, so until the move finishes, a work item can be any of these:

- **An Asana card:** read its description, subtasks, and dependencies with `get_task`, **and every comment** with `get_task_stories`, as the global Asana rule says. Decisions get made in comment threads, and a read of the description alone misses them.
- **A QuestLog issue:** a QuestLog ID such as `QL-90` names an issue file in `~/QuestLog/<repo>/`; `elixir ~/QuestLog/ql.exs path QL-90` prints its path, and that file is the spec. An issue that moved to GitHub is closed, and its Resolution links its GitHub issue. Work that GitHub issue instead.
- **A GitHub issue:** named as `#123`, `123`, or its URL. It must belong to the repo you are in, so stop when a URL names another repo. Read its body with `gh issue view <n>`, **and every comment** with `gh issue view <n> --comments`: outside a terminal, `--comments` prints the comments without the body. Read where it sits with `gh issue view <n> --json state,parent,subIssues,blockedBy`. Each of `subIssues` and `blockedBy` holds a `totalCount` and its `nodes`. An issue with sub-issues is an epic, so ask which sub-issue to build. An issue whose `blockedBy` nodes include an open issue is not ready to build. A body line `Asana card: <URL>` links its card; read that card as above, because its comments can hold decisions.

When the work is a bug or a security concern, check its diagnosis against git history before you build, because a wrong diagnosis leads to a fix nobody needs. In a linked worktree, do step 2's PR check first, and check the diagnosis only when the branch has no PR yet. Run `git fetch`, then read the history and the code at the remote default branch, because the local checkout may be stale.

- **The work item has a "How we got here" section with dated steps:** `/grill` already traced the history, so check only the section's claims against the current code, and read the commits to the affected code from the day before the section's last dated step, because `git log --since` with a bare date skips that morning's commits.
- **It has no such section, or the section has no dated steps:** find the commit that introduced the fault, what that commit meant to do, and what has changed around it since.

When your search finds no clear origin, say so and carry on. When the history or the current code contradicts the work item's diagnosis or its requested fix, stop. Tell the user what the work item claims, what the evidence shows, and which commits show it.

If the work is not settled enough to build, stop and say so. `/grill` settles it; `/to-tickets` splits it when it is settled but too big for one branch. Neither is something to push through.

## 2. Branch

In a linked worktree, the global Worktrees rule governs this step. Check the branch's PR first:

- **The PR has merged or closed:** stop, and give the user the `git fetch && wt herdr …` command from that rule.
- **The PR links a different work item from the one you were given:** stop, and give the user the same command. Each work item gets its own worktree. For a QuestLog issue, the PR belongs to it only when the issue's `prs` list holds the PR's number. For a GitHub issue, the PR belongs to it only when the PR body's first line closes the issue or says the PR is part of it, such as `Closes #123` or `Part of #123`. An issue that moved from QuestLog also owns a PR whose first line names its old ID, which the issue body's "Moved from QL-90" line gives.
- **No PR yet:** work on the current branch, and skip the commands below.
- **The PR for this task is still open:** the build is done, and the worktree is back for review. Work on the current branch, and go straight to step 6. Before you start its watcher, delete the watcher's state file for this PR, `${TMPDIR:-/tmp}/pr-feedback-seen-<owner>-<repo>-<pr-number>.txt`. That file outlives the worktree, so an earlier session's watcher may have marked comments as seen that nobody answered. The new watcher then reports every comment again. Skip any thread that already has your reply.

In the primary checkout, branch off updated `main`:

```
git checkout main && git pull --ff-only
git checkout -b zorn/<short-slug>
```

The slug is a few kebab-case words taken from the card's name or the issue's title, not the whole name or title. The card URL goes in the PR body, and that link is what ties the work back to its card. For a QuestLog issue, the PR number in the issue's `prs` list is the tie instead. For a GitHub issue, the tie is the `Closes #123` or `Part of #123` line that `pull-request` writes.

## 3. Build with TDD

Hand off to `tdd` and stay inside its loop. Its rules bind here: seams confirmed with the user before any test is written, one vertical slice at a time, red before green.

Run the project's typecheck and the test file under change as you go; run the full suite once before moving on.

## 4. Review before the PR exists

Run `diff-review` against `main`. Reviewing here rather than after pushing is the whole point of the ordering — the diff is still cheap to change.

Before you apply anything from either review, note the branch's `HEAD` SHA as the **review point**. Commit each review's fixes before the next review runs. Then the fixes form a commit range that the re-review below can target.

Apply what it recommends. Findings arrive as a numbered decision list, and that skill's contract governs how the user's reply is read.

Once those changes are applied, run `code-review` yourself through the Skill tool. It hunts correctness bugs, which `diff-review` targets only for races between two people, or a person and a background job, and no bot reviews the PR after it opens — so this is the last bug-hunting pass before a person sees the change. It runs after the `diff-review` changes so that it reviews the code that will ship, those changes included.

Pass `high main..HEAD`: `high` is the effort level, and the range is the target. Use the repo's default branch in place of `main`. A bare branch name is a target, not a base, so `high main` reviews main's own code and never sees this branch. Never pass `max` or `ultra` unless the user asks: those levels start many reviewer subagents and cost the most. Leave out `--fix` and `--comment`. Present its findings as a decision list, and apply them the same way as `diff-review`'s.

Then re-review the fixes in a fresh subagent. First scan `git diff <review point>..HEAD` for a write path, as `diff-review` step 7 defines one, because the scan decides the subagent's tasks. Start the subagent with the Agent tool, and have it run `code-review` through the Skill tool with `high <review point>..HEAD` as its target and return the findings unchanged. The range holds only the commits that fixed findings from both reviews. The subagent matters because it has never seen the conversation that wrote those fixes, so it does not share that conversation's framing. A `code-review` called from this session may run inside it. Code written to fix a review finding gets less scrutiny than the original change: in a three-month sample, three of the four catchable high-severity bugs that reached a human reviewer sat in fix commits. zorn-rxv/dotfiles ADR 0006 records the evidence and why this beats a second whole-branch review. Settle its findings the same way as before.

When the scan finds a write path, give the same subagent a second task: apply `diff-review`'s Multi-user axis to the range. It reads `~/.claude/skills/diff-review/reference/multi-user-baseline.md` and the Multi-user brief in step 8 of `~/.claude/skills/diff-review/SKILL.md`. It follows that brief with `git diff <review point>..HEAD` as the diff and `git log <review point>..HEAD --oneline` as the commit list. It does not invoke the `diff-review` skill, which would run all six axes. It returns those findings unchanged under their own heading. Present them as `diff-review` step 9 does, including its rule for keeping a race, and settle them like the others. Each later re-review repeats the scan on its own range. A fix often adds a lock or a guard to one path, and races enter there after the pre-PR review has run. zorn-rxv/dotfiles ADR 0007 records the evidence.

If the re-review led to new fixes, re-review again, from the previous re-review's `HEAD` to the new `HEAD`. Stop after two re-reviews. If the second one still finds something, apply what is settled, tell the user that the cap was reached, and carry on without stopping before the push, because the PR opens as a draft and only the user marks it ready. The second re-review's fixes have had no review. Fixes that keep producing findings need a person's look, so note those commits for step 5. Skip the re-review entirely when neither review led to a change, since the range is empty.

Move to step 5 only after the last review's findings are settled. If the skill cannot run, say so and stop. Do not proceed as though the pass happened when it did not.

Then list the pages the change touches, so the user can check them by hand without asking. Give each one as a full URL on this worktree's dev server port, with the role to sign in as and what to look for. When the change shows on no page, say so in one line.

## 5. Push and open the PR

Push the branch, then hand off to `pull-request`. It owns the body and the opening — the story, the flavor, the reviewer's evidence, and the checks that run before `gh pr create`. Pass it the card URL so it can read the work behind the change. For a QuestLog issue, pass the issue's path instead, so it can record the PR in that issue's `prs` list. For a GitHub issue, pass its number, so it can write the line that links the PR to the issue.

Two things it needs from here that it cannot see on its own. First, when step 4 reached the re-review cap, add one item to `Worth a reviewer's attention` that names the second re-review's fix commits, because no review has read them. Second, carry over the findings from step 4 that you declined and a reviewer might reasonably overturn — a trade-off you picked a side on, a risk you are accepting, a deviation from the task. Leave out false positives, nits, and out-of-scope suggestions; the PR body is for a reviewer who has not seen the work, not a log of the review.

## 6. Work the review feedback

Reviews come from people once the user marks the draft ready, and they can arrive hours later. Watch the checks and any early comments — **as a `Monitor` command, never as a blocking foreground call**:

```
Monitor(
  description: "PR feedback and checks on #<pr-number>",
  command: "WATCH_SETTLE=1 WATCH_SETTLE_REVIEWS=0 ~/.claude/skills/implement/scripts/watch-pr-feedback.sh <pr-number>",
)
```

The script polls until told to stop, so running it in the foreground buys nothing and burns the whole tool timeout while showing you nothing. `Monitor` turns each new item into a notification that arrives while you keep working. `WATCH_SETTLE=1` with `WATCH_SETTLE_REVIEWS=0` ends the watch once the checks finish and the PR goes quiet, instead of waiting for a review that may not come today.

When the user says reviews have arrived, run the same command again. It reports only what it has not reported before.

It emits one line per new inline review comment, review summary, or PR comment, and one per check that fails or is canceled — so a crashed job does not read as silence. It remembers what it has already reported, so nothing is announced twice, which also means a second run against the same PR is silent until you delete its state file. Progress goes to stderr, so `Read` the monitor's output file to see elapsed time and the check rollup without waiting for an event.

**Evaluate every comment before acting on it.** Declining a comment is a legitimate outcome; ignoring one is not.

Reply in each thread:

```
gh api repos/<owner>/<repo>/pulls/<pr>/comments/<comment-id>/replies -f body="$(cat reply.md)"
```

Write the body to a file and pass it with `$(cat …)` — an inline body loses backticks in fish, silently.

A reply is a sentence or two saying what you did or why you did not. "Fixed in `<sha>`" is complete; so is a declined finding with its reason. An unanswered thread reads as one you missed. Hand each reply file to `scannable` as a thread reply before you post it.

When a review changes what the PR body should say, such as a finding you now decline, rewrite the body through `pull-request`.

**Log the escapes.** An escape is a comment that finds a real problem the step 4 review could have caught from the diff and the repo alone. A finding that needed outside context, such as product intent, an unwritten team preference, or production data, is not an escape, and neither is a nit. The log turns each review a person gives into a lesson for the pre-PR review, so the same kind of miss does not reach a person twice.

Add one line per escape to `~/QuestLog/_escapes/<repo>/log.md`, in the format the file states, where `<repo>` is the repo's directory name. Mark the line `fix-commit` when the code under the comment came from a commit that fixed an earlier review finding, because those commits are where most catchable bugs got through. When the repo has no log yet, create one with the same three parts as an existing log: the definition, a Patterns table, and an Entries list. The log lives outside the repo because it records the author's misses and paraphrases a teammate's comments.

When the escape matches a pattern in the table, add the PR to that pattern's row, or start a new row. On a pattern's second occurrence, propose a checklist line for it to the user. A general bug pattern goes into `diff-review`, worded generically, because dotfiles is public. A convention of one repo goes into that repo's `AGENTS.md`. Fill in the pattern's "Graduated to" column only after the user agrees. Then commit the log with `elixir ~/QuestLog/ql.exs sync`.

## 7. Done

The work is done when checks are green, the branch is pushed, and every review thread that has arrived has a reply. While the PR is still a draft, say so, and say that `gh pr ready <n>` asks for peer review.

Report which comments you applied and which you declined, and which ones you logged as escapes. A summary listing only the fixes hides the judgment calls, and those are the ones worth the user's attention.

Say what the change needs beyond merging — a re-link, a reload, a restart, or a doc that now describes it wrongly — or that it needs nothing. The user should not have to ask.

Marking the PR ready and merging it are the user's calls. Leave both to them.
