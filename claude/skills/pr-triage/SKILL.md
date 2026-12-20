---
name: pr-triage
description: Triage every open pull request in a repo to clear the deck — which of yours have feedback to answer or have drifted from main, and which of your teammates' are ready for your review or have answered it.
argument-hint: "owner/repo (default: the current repo)"
disable-model-invocation: true
license: MIT
---

You are doing **triage**: sorting every open pull request by how urgently the user must act on it, so they can clear the deck. [`scripts/pr_facts.py`](scripts/pr_facts.py) gives each pull request a `state` and a `tier`, and its comments hold the rules. Your work is to read what is waiting and boil each pull request down to one line. Leave the state and tier as the script set them. When one looks wrong, report it as a script bug in the report's last line.

## Steps

1. **Gather the facts.** From the directory you are working in, run `python3 ~/.claude/skills/pr-triage/scripts/pr_facts.py [owner/repo]`, and save its output in the scratchpad. Without an argument the script reads the repo of the current directory. So do not `cd` into the skill's directory to run it: that directory is in the dotfiles repo, and the script would find no open pull requests there. Done when you have the JSON.

2. **Read what is waiting.** For each pull request in tier `red` or `yellow`, read every item in `waiting_threads` and `new_comments`. For a `ready-to-merge` pull request, also read its `review_notes`, since an approval can name a hold. An excerpt that ends in `…` is cut off, so read the whole comment with `gh pr view <n> --comments` for a top-level comment, or `gh api repos/<repo>/pulls/<n>/comments` for a thread. Done when you can say in one sentence what the items ask of the user, such as "3 of 8 replies are bug fixes worth checking".

3. **Write the report** in the layout below. Keep each thread's own line for `detail <n>`.

## Verbs

Each pull request in the report leads with the verb for its state.

| State | Verb | What the line says |
| --- | --- | --- |
| `feedback` | Answer | Who is waiting, and the gist of what they ask. |
| `blocked` | Unblock | Conflicts, failing CI, or both. |
| `ready-to-merge` | Merge | Any hold the PR body, its comments, or its `review_notes` name. |
| `waiting-on-review` with `stale` | Update | Commits behind its base, and the merge base's age. |
| `re-review` | Re-review | What the author answered or pushed since your last review. When `my_review` is `APPROVED`, say you already approved. |
| `ready-for-review` | Review | Whose PR it is. When `approved_by` names someone, say the required approval is in. |

When `base` is not the repo's default branch, the pull request is stacked, so add "stacked on `<base>`".

## Report layout

```
🔴 **Someone is waiting on you**
- #582 **Review**: Sam's PR has no approval yet

🟡 **When you have time**
- #563 **Re-review**: Sam answered your threads after you approved
- #559 **Merge**: once the upstream fix reaches prod

⚪ **Nothing for you:** 10 PRs (7 on review, 3 on Sam)
```

- 🔴 holds tier `red`, 🟡 holds tier `yellow`, and ⚪ counts tier `none`. Leave out an empty section.
- Each item is one line: the PR number, the verb in bold, and one clause. Order the items within a section as the Verbs table orders them.
- The ⚪ line groups its count by who the PRs wait on.
- End with one line: "Say `detail <n>` for a PR's threads, or `/dispatch <n>` to work on it." Add any script `warnings` after it.

## Detail

When the user says `detail <n>`, give that pull request's URL, then one line for each waiting item from step 2: who said it, the file when it is a thread, and what it asks for. An item that only thanks or acknowledges asks for nothing; say so on its line. Then add drift as "N commits behind `<base>`, merge base D days old".
