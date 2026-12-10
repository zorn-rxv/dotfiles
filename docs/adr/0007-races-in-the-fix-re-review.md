# Races in the Fix Re-Review

The fix-commit re-review from [ADR 0006](0006-re-review-the-fix-commits.md), which this extends, now applies `diff-review`'s Multi-user axis to the fix range as well as `/code-review`, when the range shows a write path. Races between two users were the most common escaped finding in the same three-month sample: five pull requests. In three of the five, the race entered after the pre-PR review ran, in a fix commit or in work committed with the fixes. The axis, unchanged and rerun on the code the human reviewer saw, flagged all three on the reviewer's line.

## Consequences & Tradeoffs

We rejected two alternatives. A full `diff-review` over the fix range would rerun five axes that the fixes rarely need again. A sharper axis prompt alone would not help, because the axis cannot flag code it never sees.

The same investigation changed `diff-review` in two smaller ways. One escape was flagged by the axis and then recommended Keep because its window was short and a lock might deadlock, so a race now stays Keep only when the code records the outcome as a choice. One escape was a background job racing a person's edit, which the baseline did not cover, so it now has two items for that case. The fifth escape was a race between two local processes, which sits outside this axis.
