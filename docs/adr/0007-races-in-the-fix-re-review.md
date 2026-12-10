# Races in the Fix Re-Review

The fix-commit re-review from [ADR 0006](0006-re-review-the-fix-commits.md), which this extends, now runs `diff-review`'s Multi-user axis on the fix range alongside `/code-review`, when the range shows a write path. In ADR 0006's three-month sample, races between two actors were the most common escaped finding, with five escapes. In three of the five, the race entered after the pre-PR review ran, in a fix commit or in work committed with the fixes. The axis, unchanged and rerun on the code the human reviewer saw, flagged all three on the reviewer's line.

## Consequences & Tradeoffs

We rejected two alternatives. A full `diff-review` over the fix range would rerun five axes that the fixes rarely need again. A sharper axis prompt alone would not help, because the axis cannot flag code it never sees.

The same investigation changed `diff-review` in two smaller ways. On one of the three pull requests above, the axis had flagged a related race on another path at review time. The summary step recommended Keep, because the window was short and a lock might deadlock. The escaped race came later, in the fix for a related finding. A race now stays Keep only when a comment or a documented standard records the outcome as a choice. The fourth escape was a background job racing a person's save. The Multi-user baseline did not cover that case, so the baseline now has two items for it. The fifth escape was a race between two local processes, which sits outside this axis.
