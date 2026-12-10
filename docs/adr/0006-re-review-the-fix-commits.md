# Re-Review the Fix Commits

> **Extended by [ADR 0007](0007-races-in-the-fix-re-review.md)** — when the fix range shows a write path, the re-review also applies `diff-review`'s Multi-user axis to it.

`/implement` reviews a change twice before its pull request opens, with `diff-review` and then `/code-review high`, but human reviewers still found real bugs afterward. We added a fresh-context re-review of only the commits that fixed the first reviews' findings, and an escaped-defect log that grows a checklist from what reviewers catch later. We did not run `/code-review` a second time over the whole branch. The evidence showed that the bugs got through in the fix commits and in recurring blind spots, and a repeat of the same reviewer over the same diff would likely repeat the same blind spots.

## Consequences & Tradeoffs

The evidence came from three months of one work repo's pull requests: 74 reviewer findings on 18 pull requests. Eight were high severity, and four of those were visible in the diff alone. Three of those four sat in commits that fixed an earlier review finding, which no reviewer saw again before the pull request opened. The other misses clustered in nine patterns that need reasoning across files, such as races between two users, audit rows that do not match what happened, and side effects that fire before commit.

A whole-branch second pass was rejected because it spends a full review to cover a small diff, and its fresh look is only as different as its prompt. The re-review loops until a pass comes back clean, capped at two passes, so a fix that keeps producing new findings goes to the user instead of spinning.

Token cost was weighed and did not decide it. Two further changes wait on a conversation with the main human reviewer about how they review: a checklist lens in `diff-review` seeded with the nine patterns, and reviewer access to dependency source and overlapping open pull requests.
