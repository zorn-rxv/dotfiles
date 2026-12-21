# Budget Hook Fails Closed

The budget hook from [ADR 0008](0008-enforce-scannable-writing.md), which this extends, now stops three kinds of post that it let through before. It denies a `gh` post whose body it cannot read, because that body could be any length: on 2026-12-21, nine issue bodies named through a shell variable posted unchecked, and three ran over budget. It denies broken `<details>` markup, and no `# overage:` line overrides that, because an unclosed block hides the rest of the post and has no fair case. And it skips the word budget for a wayfinder post, whose body opens with `<!-- wayfinder -->`, because agents read those posts while they work the map. Issues #137 and #134 hold the detail.

## Consequences & Tradeoffs

Failing closed denies some posts that fit, such as a body that an earlier command wrote. We accept one retry with a literal path over an unchecked post on GitHub, which is harder to undo. An `# overage:` line still turns the deny into my approval prompt.

The wayfinder marker is an exemption that the model places itself, which ADR 0008 rejected for posts people read. We accept it only because a wayfinder post's reader is an agent. The marker must open the body, so a post that quotes it keeps its budget. Marker use deserves a look in the #123 re-audit, since an agent could put it on a post meant for people.

We rejected a label such as `--label decision` as the signal, because only `gh issue create` names labels, and a comment or an edit carries none.
