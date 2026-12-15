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

# Nine minutes covers a fresh deps fetch and a seed. A step still running
# then is stuck, not slow. Tests shorten it.
limit="${POST_START_WAIT_SECONDS:-540}"
minutes=$(((limit + 59) / 60))
# The Bash tool stops a command after two minutes unless told otherwise, and
# allows at most ten. The limit plus a minute stays inside that.
timeout_ms=$(((limit + 60) * 1000))

# As in worktrunk/hooks/lib/post-start-status: a process id passes for the
# step only while the process with it has the recorded start time. The fixed
# locale and zone keep the text the same across shells.
started_at() {
  local started
  started="$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$1" 2>/dev/null)" || return 1
  read -r started <<<"$started"
  printf '%s\n' "$started"
}

# As in worktrunk/hooks/lib/post-start-status: a record with no start time,
# as where ps cannot report one, is not live. A process id alone could
# belong to an unrelated process after a reboot, and pass for the step. On a
# host where ps reports no start time, a live step therefore reads as
# stopped. That is a wrong message, which beats a worktree stuck for good.
alive() {
  [ -n "${2:-}" ] && [ "$(started_at "$1" || true)" = "$2" ]
}

# One `<state> [exit status]` line for a record. A record that can no longer
# change gets a state of its own, so nothing waits on it:
#   stopped    `running`, but its process is gone. A SIGKILL, a crash, or a
#              reboot skips the hook's exit trap.
#   unstarted  `pending` for longer than the wait limit. A repo's own
#              pre-start steps run after the one that wrote it, so a shorter
#              grace would call a slow pre-start a failure.
# An unreadable or unrecognized record reads as `unknown`, and counts as not
# finished yet.
state_of() {
  local file="$1" line state="" first="" rest=""
  line="$(cat "$file" 2>/dev/null || true)"
  read -r state first rest <<<"$line" || true
  case "$state" in
    running)
      if [ -z "$first" ]; then
        state=unknown
      elif ! alive "$first" "$rest"; then
        # The step can finish between the read and the process check. Only a
        # record that still holds the same running line has lost its process.
        if [ "$(cat "$file" 2>/dev/null || true)" != "$line" ]; then
          state_of "$file"
          return
        fi
        state=stopped
      fi
      ;;
    pending)
      if [[ ! "$first" =~ ^[0-9]+$ ]]; then
        state=unknown
      elif [ $(($(date +%s) - first)) -ge "$limit" ]; then
        state=unstarted
      fi
      ;;
    ok | failed) ;;
    *) state=unknown ;;
  esac
  printf '%s %s\n' "${state:-unknown}" "$first"
}

# One `<hook> <state> [exit status]` line per record.
states() {
  local file
  for file in "$records"/*; do
    [ -f "$file" ] || continue
    # Hook names have no dot. A name with one is the writer's temporary file,
    # or a claim file an earlier version of the writer left behind.
    case "${file##*/}" in *.*) continue ;; esac
    printf '%s %s\n' "${file##*/}" "$(state_of "$file")"
  done
}

unfinished() {
  grep -qE '^[^ ]+ (pending|running|unknown) ' <<<"$1"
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
    unstarted)
      printf 'Worktree setup never ran: %s post-start did not start after pre-start.\n' "$1"
      printf 'The databases for this worktree may be missing.\n'
      stop_advice
      ;;
  esac
}

case "${1:-}" in
  "")
    while read -r name state detail; do
      case "$state" in
        pending | running | unknown)
          printf 'Worktree setup is still running in the background (%s post-start).\n' "$name"
          printf 'Before the first command that uses the databases, such as tests,\n'
          # The backticks are literal, marking the command to run.
          # shellcheck disable=SC2016
          printf 'migrations, or the server, run `~/.claude/hooks/post-start-status.sh --wait`.\n'
          printf 'Give that Bash call a timeout of %s ms, because it can wait up to\n' "$timeout_ms"
          printf '%s minutes. It returns once setup finishes. It fails if setup failed,\n' "$minutes"
          printf 'or if setup is still running after %s minutes.\n' "$minutes"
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
        pending | running | unknown)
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
