# Races in the Fix Re-Review

The fix-commit re-review from [ADR 0006](0006-re-review-the-fix-commits.md), which this extends, now runs `diff-review`'s Multi-user axis on the fix range alongside `/code-review`, when the range shows a write path. In ADR 0006's three-month sample, races between two actors were the most common escaped finding, with five escapes. In three of the five, the race entered after the pre-PR review ran, in a fix commit or in work committed with the fixes. The axis, unchanged and rerun on the code the human reviewer saw, flagged all three on the reviewer's line.

## Consequences & Tradeoffs

We rejected two alternatives. A full `diff-review` over the fix range would rerun five axes that the fixes rarely need again. A sharper axis prompt alone would not help, because the axis cannot flag code it never sees.

The same investigation changed `diff-review` in two smaller ways. First, one of the three late escapes came in through the fix for a race that the axis had flagged on another path at review time. The summary step had recommended Keep for that flagged race, because the window was short and a lock might deadlock. A race now stays Keep only when a comment or a documented standard records the outcome as a choice. Second, the fourth escape was a background job racing a person's save, which the axis did not consider. The axis now treats a background job as a second actor: the baseline has two items for it, a job change triggers the axis, and the brief traces between a job and the code that queues it. The fifth escape was a race between two local processes, which sits outside this axis.
