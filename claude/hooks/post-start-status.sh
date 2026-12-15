#!/usr/bin/env bash
#
# Tell a Claude Code session how its worktree's post-start steps went.
#
# worktrunk/hooks/lib/post-start-status records each step in the worktree's
# git directory. wt runs those steps in the background, and dispatch starts an
# agent as soon as the worktree opens, so a step is often still running when
# the session starts.
#
#   (no argument)  the SessionStart hook: report any step that is still
#                  running or that failed. Silent everywhere else, because it
#                  runs in every session.
#   --wait         for the agent, before its first database use: wait for
#                  every step, then exit nonzero if one failed or is still
#                  running at the limit.

set -euo pipefail

# Outside a git repo, or in one no hook has touched, there is nothing to say.
git_dir="$(git rev-parse --absolute-git-dir 2>/dev/null)" || exit 0
records="$git_dir/wt-post-start"
[ -d "$records" ] || exit 0

# Ten minutes covers a fresh deps fetch and a seed. A step still running then
# is stuck, not slow. Tests shorten it.
limit="${POST_START_WAIT_SECONDS:-600}"

# One `<hook> <state> [exit status]` line per record.
states() {
  local file
  for file in "$records"/*; do
    [ -f "$file" ] || continue
    printf '%s %s\n' "${file##*/}" "$(head -n 1 "$file")"
  done
}

# The backticks in these messages are literal, marking each command to run.
# shellcheck disable=SC2016
report_failed() {
  printf 'Worktree setup failed: %s post-start exited %s, so the databases for this\n' "$1" "${2:-with an unknown status}"
  printf 'worktree may be missing or incomplete. Tell the user before you run anything\n'
  printf 'that needs them, and do not try to repair the setup yourself.\n'
  printf '`wt config state logs get` lists the log.\n'
}

case "${1:-}" in
  "")
    while read -r name state code; do
      case "$state" in
        running)
          # shellcheck disable=SC2016
          printf 'Worktree setup is still running in the background (%s post-start).\n' "$name"
          # shellcheck disable=SC2016
          printf 'Before the first command that uses the database, such as tests,\n'
          # shellcheck disable=SC2016
          printf 'migrations, or the server, run `~/.claude/hooks/post-start-status.sh --wait`.\n'
          printf 'It returns once setup finishes, and fails if setup failed or is still\n'
          printf 'running after %s minutes.\n' "$((limit / 60))"
          ;;
        failed) report_failed "$name" "$code" ;;
      esac
    done < <(states)
    ;;
  --wait)
    deadline=$((SECONDS + limit))
    # Captured before matching, so pipefail never cuts the list short.
    current="$(states)"
    while [[ "$current" == *" running"* ]] && [ "$SECONDS" -lt "$deadline" ]; do
      sleep 1
      current="$(states)"
    done

    status=0
    while read -r name state code; do
      case "$state" in
        ok) printf '%s post-start finished.\n' "$name" ;;
        running)
          printf '%s post-start is still running after %s seconds. Tell the user,\n' "$name" "$limit"
          # shellcheck disable=SC2016
          printf 'and do not try to repair the setup yourself. `wt config state logs get`\n'
          printf 'lists its log.\n'
          status=1
          ;;
        *)
          report_failed "$name" "$code"
          status=1
          ;;
      esac
    done <<<"$current"
    exit "$status"
    ;;
  *)
    printf 'usage: %s [--wait]\n' "${0##*/}" >&2
    exit 64
    ;;
esac
