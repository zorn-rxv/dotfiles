# Finding sessions

Session logs live in `~/.claude/projects/<slug>/<session-id>.jsonl`, where `<slug>` is the project's absolute path with every character that is not a letter or digit replaced by `-`. The `user` and `assistant` messages in a log record the session's `cwd` and `gitBranch`. The first line is a `mode` record and has neither.

## The repo's sessions

Each worktree gets its own slug directory, so a repo's sessions are spread across several. `<repo path>` is the primary checkout's path: the parent of `git rev-parse --path-format=absolute --git-common-dir`, which gives the same answer from any worktree. Find candidate directories by name: the slug of `<repo path>`, and every directory whose name starts with that slug followed by `-`. Another repo can share the slug: the worktree `~/Repos/dotfiles.zorn` and the separate repo `~/Repos/dotfiles-zorn` get the same directory. Keep a session only when its `cwd` passes one of two tests:

- **The worktree still exists:** `git -C <cwd> rev-parse --path-format=absolute --git-common-dir` prints the same path as it does in `<repo path>`.
- **The worktree is gone:** the `cwd` no longer exists. Merging, `/dispatch release`, and `/dispatch clean` remove worktrees, so most past sessions fall here. Keep the session when its `cwd` was, or sat under, one of these paths:
  - `<repo path>.<anything>`, worktrunk's default layout, which `wt herdr` uses
  - `<repo path>/.claude/worktrees/`, where Claude puts its own worktrees

## Resolving a name

Resolve a named session from the repo's sessions. Leave the current session out, because it can be on the same branch.

- **A branch** resolves to the newest session whose `gitBranch` is that branch.
- **`ql-90`, `issue-123`, or `asana-123456`** resolves through the newest session that starts with the `/implement` call from `/dispatch`. A re-dispatch starts a new one, perhaps on a new branch. The log records that call as `<command-name>/implement</command-name>`, with the work item in `<command-args>`: `QL-90`, `#123`, or an Asana card URL whose last number, the card GID, ends in `123456`. Take that session's `gitBranch`, and resolve the branch as above, so work done after a `/clear` counts too.
- **`pr-123`** resolves to the branch of pull request 123, from `gh pr view 123 --json headRefName`, and then to that branch's newest session.
