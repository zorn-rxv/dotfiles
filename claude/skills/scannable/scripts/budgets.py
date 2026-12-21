"""The word budget for each kind of post, in visible words.

The skill edits a draft to the table in SKILL.md. The PreToolUse hook in
claude/hooks/scannable-budget.py reads these numbers to decide when to stop a
post. bin/test-scannable fails when the two disagree.
"""

BUDGETS = {
    "PR body": 150,
    "Review summary": 40,
    "Inline review comment": 60,
    "Thread reply": 30,
    "Issue body": 200,
    "Issue or PR comment": 100,
    "Discussion post": 250,
    "Asana card, Problem and Solution": 120,
}
