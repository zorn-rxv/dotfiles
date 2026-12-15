#!/usr/bin/env python3
"""Gather the facts pr-triage reports on, and assign each open PR one state.

Usage: pr_facts.py [owner/repo]   (default: the repo of the current directory)

Prints one JSON document. The script owns every rule that turns GitHub data
into a state, so two runs over the same data always sort a PR the same way;
the agent's job is to read the excerpts and say what each one asks for.

Rules this script encodes, and why:

- Bots are ignored. The preview-deploy bot comments on every PR, and counting
  it would make every PR look like it has fresh feedback.
- A review thread is judged by who spoke last, not by whether it is resolved.
  The team leaves threads open after replying, so "unresolved" is true of
  almost every thread and says nothing.
- On a teammate's PR, only threads the user took part in count. A thread
  between the author and another reviewer is not the user's to answer.
- "Since my last activity" means since the user's latest review, review
  reply, or PR comment. Commits are left out on purpose: pushing code does
  not answer a question asked in a thread.
- A pending review comment is not a reply. It stays a draft until its
  review is submitted, and no one else can see it.
- Only COMMENTED and CHANGES_REQUESTED review bodies are feedback. An
  approval's "LGTM, nice work" asks nothing of the author. APPROVED and
  DISMISSED bodies go in `review_notes` instead, because one can still name
  a hold on merging, and GitHub dismisses a stale approval after a push.
- Only approvals from people with write access count, as GitHub counts
  them, so a drive-by approval from outside the team does not. When the base
  branch requires no review, one such approval is enough to merge, unless
  another reviewer's latest review requests changes.
- A head commit with no checks counts as passing once it is older than
  CHECKS_GRACE_MINUTES. Right after a push, the new head has no checks until
  CI registers them. A [skip ci] commit, or one a paths filter skips, never
  gets any.
"""

import json
import subprocess
import sys
from datetime import datetime, timezone

# A branch whose merge base with main is at least this old gets the `stale`
# flag. Commit counts alone mislead: ten commits can land on main in an hour.
STALE_DAYS = 7
# How long a new head commit with no checks counts as waiting for CI to
# register them. After that, it is a commit CI skipped.
CHECKS_GRACE_MINUTES = 10
EXCERPT_CHARS = 400

# Review authors whose approval GitHub counts: people with write access.
TEAM_ASSOCIATIONS = ("OWNER", "MEMBER", "COLLABORATOR")

# How many items the query reads from each list. They are passed to the query
# as variables, so the warnings and the query cannot disagree.
PAGE = {"prs": 50, "commits": 50, "reviews": 50, "comments": 30, "threads": 50, "threadComments": 30}

QUERY = """
query($owner: String!, $name: String!, $prs: Int!, $commits: Int!, $reviews: Int!,
      $comments: Int!, $threads: Int!, $threadComments: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequests(states: OPEN, first: $prs, orderBy: {field: CREATED_AT, direction: DESC}) {
      pageInfo { hasNextPage }
      nodes {
        number title url isDraft createdAt updatedAt
        mergeable reviewDecision baseRefName headRefOid
        author { __typename login }
        commits(last: $commits) {
          totalCount
          pageInfo { hasPreviousPage }
          nodes { commit { committedDate statusCheckRollup { state } } }
        }
        reviews(last: $reviews) {
          pageInfo { hasPreviousPage }
          nodes { author { __typename login } authorAssociation state submittedAt body url }
        }
        comments(last: $comments) {
          pageInfo { hasPreviousPage }
          nodes { author { __typename login } createdAt body url }
        }
        reviewThreads(first: $threads) {
          pageInfo { hasNextPage }
          nodes {
            isResolved isOutdated path line
            comments(last: $threadComments) {
              pageInfo { hasPreviousPage }
              nodes { author { __typename login } createdAt body url state }
            }
          }
        }
      }
    }
  }
}
"""


def gh(*args):
    result = subprocess.run(["gh", *args], capture_output=True, text=True)
    if result.returncode != 0:
        # A failed lookup must stop the run: reading it as "no data" would
        # report a PR as having nothing waiting when it was never checked.
        sys.exit(f"gh {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def days_since(moment, now):
    return round((now - moment).total_seconds() / 86400, 1) if moment else None


def is_human(author):
    # A deleted account comes back as null; treat it like a bot, since no
    # one is left to answer.
    return bool(author) and author.get("__typename") != "Bot"


def login(author):
    return author["login"] if author else None


def excerpt(body):
    text = " ".join((body or "").split())
    return text if len(text) <= EXCERPT_CHARS else text[: EXCERPT_CHARS - 1] + "…"


def human_comments(nodes):
    return [c for c in nodes if is_human(c["author"])]


def submitted(nodes):
    # A PENDING review comment belongs to a review the user has not
    # submitted yet. No one else can see it, so it answers nothing.
    return [c for c in nodes if c.get("state") != "PENDING"]


def drift(repo, pr, now):
    """How far the PR's head trails its base branch."""
    data = json.loads(
        gh("api", f"repos/{repo}/compare/{pr['baseRefName']}...{pr['headRefOid']}")
    )
    base_date = parse_time(data["merge_base_commit"]["commit"]["committer"]["date"])
    return data["behind_by"], days_since(base_date, now)


def latest_by_reviewer(reviews, decisive_only):
    """Each reviewer's latest review, optionally only APPROVED/CHANGES_REQUESTED."""
    latest = {}
    for review in sorted(reviews, key=lambda r: r["submittedAt"] or ""):
        if not is_human(review["author"]) or not review["submittedAt"]:
            continue
        if decisive_only and review["state"] not in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            continue
        latest[login(review["author"])] = review
    return latest


def facts_for(repo, pr, me, now, warnings):
    author = login(pr["author"])
    mine = author == me
    commits = [c["commit"] for c in pr["commits"]["nodes"]]
    last_commit = commits[-1] if commits else None
    rollup = last_commit and last_commit["statusCheckRollup"]
    ci = rollup["state"] if rollup else None
    behind_by, merge_base_age_days = drift(repo, pr, now)

    # The list of review threads is read from its oldest end. Every other list
    # is read from its newest end, so a cut-off list loses its oldest items.
    # Those can still hold the user's last activity, so each cut adds a warning.
    number = pr["number"]
    if pr["reviewThreads"]["pageInfo"]["hasNextPage"]:
        warnings.append(f"#{number}: more than {PAGE['threads']} review threads; "
                        f"only the first {PAGE['threads']} were read")
    for key, what in (("commits", "commits"), ("reviews", "reviews"), ("comments", "PR comments")):
        if pr[key]["pageInfo"]["hasPreviousPage"]:
            warnings.append(f"#{number}: more than {PAGE[key]} {what}; only the newest {PAGE[key]} were read")
    if any(t["comments"]["pageInfo"]["hasPreviousPage"] for t in pr["reviewThreads"]["nodes"]):
        limit = PAGE["threadComments"]
        warnings.append(f"#{number}: more than {limit} comments in a review thread; "
                        f"only the newest {limit} were read")

    reviews = pr["reviews"]["nodes"]
    issue_comments = human_comments(pr["comments"]["nodes"])
    threads = [
        {**thread, "comments": human_comments(submitted(thread["comments"]["nodes"]))}
        for thread in pr["reviewThreads"]["nodes"]
    ]

    # The user's latest activity: any review, thread reply, or PR comment.
    my_times = [parse_time(r["submittedAt"]) for r in reviews if login(r["author"]) == me and r["submittedAt"]]
    my_times += [parse_time(c["createdAt"]) for c in issue_comments if login(c["author"]) == me]
    for thread in threads:
        my_times += [parse_time(c["createdAt"]) for c in thread["comments"] if login(c["author"]) == me]
    my_last = max(my_times) if my_times else None

    # Threads whose last human word belongs to someone other than the user.
    waiting_threads = []
    for thread in threads:
        comments = thread["comments"]
        if not comments or thread["isResolved"]:
            continue
        participants = {login(c["author"]) for c in comments}
        last = comments[-1]
        if login(last["author"]) == me:
            continue
        if not mine and me not in participants:
            continue
        waiting_threads.append({
            "path": thread["path"],
            "line": thread["line"],
            "outdated": thread["isOutdated"],
            "last_author": login(last["author"]),
            "last_at": last["createdAt"],
            "after_my_last_activity": my_last is None or parse_time(last["createdAt"]) > my_last,
            "excerpt": excerpt(last["body"]),
            "url": last["url"],
        })

    # Top-level PR comments and review bodies from others since the user last
    # spoke. Only COMMENTED and CHANGES_REQUESTED bodies count, as the header
    # explains.
    top_level = [
        {"author": login(c["author"]), "at": c["createdAt"], "excerpt": excerpt(c["body"]), "url": c["url"]}
        for c in issue_comments
        if login(c["author"]) != me
    ]
    top_level += [
        {"author": login(r["author"]), "at": r["submittedAt"], "review_state": r["state"],
         "excerpt": excerpt(r["body"]), "url": r["url"]}
        for r in reviews
        if is_human(r["author"]) and login(r["author"]) != me and r["state"] in ("COMMENTED", "CHANGES_REQUESTED")
        and (r["body"] or "").strip() and r["submittedAt"]
    ]
    new_comments = sorted(
        (c for c in top_level if my_last is None or parse_time(c["at"]) > my_last),
        key=lambda c: c["at"],
    )
    if not mine:
        # On a teammate's PR, only the author's own words are a response to the user.
        new_comments = [c for c in new_comments if c["author"] == author]

    decisive = latest_by_reviewer(reviews, decisive_only=True)
    approved_by = sorted(
        r for r, rv in decisive.items()
        if rv["state"] == "APPROVED" and r != author and rv["authorAssociation"] in TEAM_ASSOCIATIONS
    )
    review_notes = [
        {"author": login(r["author"]), "at": r["submittedAt"], "excerpt": excerpt(r["body"]), "url": r["url"]}
        for r in reviews
        if is_human(r["author"]) and login(r["author"]) != me and r["state"] in ("APPROVED", "DISMISSED")
        and (r["body"] or "").strip() and r["submittedAt"]
    ]
    changes_requested_by = sorted(r for r, rv in decisive.items() if rv["state"] == "CHANGES_REQUESTED")

    flags = []
    if pr["mergeable"] == "CONFLICTING":
        flags.append("conflicts")
    if ci in ("FAILURE", "ERROR"):
        flags.append("ci-failing")
    elif ci in ("PENDING", "EXPECTED"):
        flags.append("ci-pending")
    if behind_by and merge_base_age_days is not None and merge_base_age_days >= STALE_DAYS:
        flags.append("stale")

    record = {
        "number": pr["number"],
        "title": pr["title"],
        "url": pr["url"],
        "author": author,
        "mine": mine,
        "draft": pr["isDraft"],
        "base": pr["baseRefName"],
        "age_days": days_since(parse_time(pr["createdAt"]), now),
        "last_commit_at": last_commit and last_commit["committedDate"],
        "ci": ci,
        "mergeable": pr["mergeable"],
        "review_decision": pr["reviewDecision"] or None,
        "behind_by": behind_by,
        "merge_base_age_days": merge_base_age_days,
        "approved_by": approved_by,
        "changes_requested_by": changes_requested_by,
        "flags": flags,
        "waiting_threads": waiting_threads,
        "new_comments": new_comments,
        "review_notes": review_notes,
    }

    blocked = "conflicts" in flags or "ci-failing" in flags
    head_age_minutes = (
        (now - parse_time(last_commit["committedDate"])).total_seconds() / 60 if last_commit else None
    )
    ci_passed = ci == "SUCCESS" or (
        ci is None and head_age_minutes is not None and head_age_minutes >= CHECKS_GRACE_MINUTES
    )

    # GitHub reports a null reviewDecision when the base branch requires no
    # review, even after a teammate approves or requests changes. In that
    # case, an approval is enough unless another reviewer's latest review
    # blocks it.
    approved = pr["reviewDecision"] == "APPROVED" or (
        pr["reviewDecision"] is None and bool(approved_by) and not changes_requested_by
    )

    if mine:
        # First match wins: the state is the one thing to do next.
        if pr["isDraft"]:
            state = "draft"
        elif waiting_threads or new_comments:
            state = "feedback"
        elif blocked:
            state = "blocked"
        elif approved and ci_passed and pr["mergeable"] == "MERGEABLE":
            state = "ready-to-merge"
        else:
            state = "waiting-on-review"
    else:
        my_decisive = decisive.get(me)
        last_commit_time = parse_time(last_commit["committedDate"]) if last_commit else None
        commits_since = sum(
            1 for c in commits if my_last and parse_time(c["committedDate"]) > my_last
        )
        record["my_review"] = my_decisive["state"] if my_decisive else ("COMMENTED" if my_last else None)
        record["my_last_activity_at"] = my_last.isoformat() if my_last else None
        record["commits_since_my_last_activity"] = commits_since
        replied = any(t["after_my_last_activity"] for t in waiting_threads) or bool(new_comments)

        if pr["isDraft"]:
            state = "draft"
        elif my_last is None:
            state = "not-ready" if blocked or "ci-pending" in flags else "ready-for-review"
        elif replied:
            state = "re-review"
        elif my_decisive and my_decisive["state"] == "APPROVED":
            state = "approved-by-me"
        elif last_commit_time and my_last and last_commit_time > my_last:
            state = "re-review"
        else:
            state = "waiting-on-author"

    record["state"] = state
    record["tier"] = tier(record)
    return record


def tier(record):
    """How urgent the PR is for the user, which sets the report section.

    red: a person is held up until the user acts. yellow: the user has
    something to do, but nobody else is blocked on it. none: nothing to do.
    An optional review is yellow, not red: the required approval is in.
    """
    state = record["state"]
    if record["mine"]:
        if state == "feedback":
            return "red"
        if state in ("blocked", "ready-to-merge"):
            return "yellow"
        if state == "waiting-on-review" and "stale" in record["flags"]:
            return "yellow"
        return "none"
    if state == "re-review":
        return "yellow" if record["my_review"] == "APPROVED" else "red"
    if state == "ready-for-review":
        return "yellow" if record["approved_by"] else "red"
    return "none"


def main():
    repo = sys.argv[1] if len(sys.argv) > 1 else gh("repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner").strip()
    owner, name = repo.split("/", 1)
    me = gh("api", "user", "-q", ".login").strip()
    now = datetime.now(timezone.utc)

    page_args = [arg for key, size in PAGE.items() for arg in ("-F", f"{key}={size}")]
    data = json.loads(gh("api", "graphql", "-f", f"query={QUERY}", "-F", f"owner={owner}", "-F", f"name={name}", *page_args))
    prs = data["data"]["repository"]["pullRequests"]
    warnings = []
    if prs["pageInfo"]["hasNextPage"]:
        warnings.append(f"more than {PAGE['prs']} open PRs; only the {PAGE['prs']} newest were read")

    records = [facts_for(repo, pr, me, now, warnings) for pr in prs["nodes"]]
    print(json.dumps({
        "repo": repo,
        "me": me,
        "generated_at": now.isoformat(timespec="seconds"),
        "stale_days": STALE_DAYS,
        "warnings": warnings,
        "prs": records,
    }, indent=2))


if __name__ == "__main__":
    main()
