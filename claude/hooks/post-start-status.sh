#!/usr/bin/env bash
#
# Tell a Claude Code session how its worktree's post-start steps went.
#
# worktrunk/hooks/lib/post-start-status records each step in the worktree's
# git directory. wt runs those steps in the background. dispatch starts an
# agent as soon as the worktree opens. So a step is often still running when
# the session starts.
#
#   (no argument)  the SessionStart hook: report each step's state. Silent
#                  where no hook left a record, because it runs in every
#                  session.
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
minutes=$(((limit + 59) / 60))

# One `<hook> <state> [detail]` line per record. A SIGKILL, a crash, or a
# reboot skips the hook's exit trap, so a `running <pid>` record whose
# process is gone reads as `stopped`. Nothing else would ever end it. An
# unreadable record reads as `unknown`, and counts as not finished yet.
states() {
  local file state detail
  for file in "$records"/*; do
    [ -f "$file" ] || continue
    case "$file" in *.tmp.*) continue ;; esac
    state=""
    detail=""
    read -r state detail <"$file" || true
    if [ "$state" = running ] && [ -n "$detail" ] && ! kill -0 "$detail" 2>/dev/null; then
      state=stopped
    fi
    printf '%s %s %s\n' "${file##*/}" "${state:-unknown}" "$detail"
  done
}

unfinished() {
  grep -qE '^[^ ]+ (running|unknown) ' <<<"$1"
}

# The backticks in this message are literal, marking the command to run.
# shellcheck disable=SC2016
stop_advice() {
  printf 'Tell the user before you run anything that needs the databases.\n'
  printf 'Do not try to repair the setup yourself.\n'
  printf '`wt config state logs get` lists the post-start log.\n'
}

report_ended() {
  case "$2" in
    ok)
      printf 'Worktree setup finished: %s post-start succeeded.\n' "$1"
      ;;
    failed)
      printf 'Worktree setup failed: %s post-start exited %s.\n' "$1" "$3"
      printf 'The databases for this worktree may be missing or incomplete.\n'
      stop_advice
      ;;
    stopped)
      printf 'Worktree setup stopped: %s post-start ended without an outcome.\n' "$1"
      printf 'The databases for this worktree may be missing or incomplete.\n'
      stop_advice
      ;;
  esac
}

case "${1:-}" in
  "")
    while read -r name state detail; do
      case "$state" in
        running | unknown)
          printf 'Worktree setup is still running in the background (%s post-start).\n' "$name"
          printf 'Before the first command that uses the databases, such as tests,\n'
          # The backticks are literal, marking the command to run.
          # shellcheck disable=SC2016
          printf 'migrations, or the server, run `~/.claude/hooks/post-start-status.sh --wait`.\n'
          printf 'It returns once setup finishes. It fails if setup failed, or if setup\n'
          printf 'is still running after %s minutes.\n' "$minutes"
          ;;
        *) report_ended "$name" "$state" "$detail" ;;
      esac
    done < <(states)
    ;;
  --wait)
    deadline=$((SECONDS + limit))
    # Captured, so the loop reads a whole list. Piped, a reader that stops
    # early would fail the pipe under pipefail.
    current="$(states)"
    while unfinished "$current" && [ "$SECONDS" -lt "$deadline" ]; do
      sleep 1
      current="$(states)"
    done

    status=0
    while read -r name state detail; do
      case "$state" in
        ok) report_ended "$name" ok ;;
        running | unknown)
          printf '%s post-start is still running after %s minutes.\n' "$name" "$minutes"
          stop_advice
          status=1
          ;;
        *)
          report_ended "$name" "$state" "$detail"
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
