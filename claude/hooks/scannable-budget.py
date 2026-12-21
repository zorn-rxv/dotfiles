#!/usr/bin/env python3
"""PreToolUse hook for Bash: stop a GitHub post that is over its word budget.

The scannable skill edits a draft down to the budget for its kind, and skills
hand their drafts to it. Discussion posts and review summaries come from ad hoc
sessions, and no skill drafts them, so this hook is the backstop. ADR 0008
records why the budget is enforced rather than advised.

It reads the body of each `gh` command that posts, measures its visible words
with the skill's own measure.py, and compares them to budgets.py:

- Within budget, or a body it cannot read: no output, so the call goes through
  the normal permission rules.
- Over budget: deny, and tell the model to run scannable first.
- Over budget, with a `# overage: <reason>` comment in the command: ask. The
  user approves or declines the post in a permission prompt. The comment never
  lets a post through by itself. Guidance that the model can waive is the
  guidance that already failed. The reason goes to a local log, not into the
  post, because a note about length tells the reader nothing.

When the hook hits a bug, it exits non-zero. Claude Code reports that without
blocking the call, so a broken hook never stops a post.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# The hook is linked into ~/.claude/hooks, and the skill into ~/.claude/skills,
# from the same repo. Resolving the link finds the skill's scripts in both the
# repo and the home directory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills/scannable/scripts"))
from budgets import BUDGETS  # noqa: E402
from measure import measure  # noqa: E402

# A body the hook cannot read, or no heredoc on stdin. Either way there is
# nothing to measure, and the post goes through unmeasured.
UNREADABLE = None


# --- Reading the command -----------------------------------------------------

# Stands in for text the shell would substitute: a heredoc's body, or the
# contents of `$(cat file)`. It cannot occur in a real command.
PLACEHOLDER = "\x00"
HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_]\w*)\1([^\n]*)\n(.*?)\n[ \t]*\2[ \t]*(?=\n|$)", re.DOTALL)
CAT_SUBSTITUTION = re.compile(r"\$\(\s*(?:cat\s+|<\s*)(['\"]?)([^\s'\"()$`]+)\1\s*\)")
HEREDOC_SUBSTITUTION = re.compile(rf"\$\(\s*cat\s*<<{PLACEHOLDER}(\d+){PLACEHOLDER}\s*\)")
OPERATORS = ("&&", "||", ";", "|", "&", "\n", "(", ")")
OVERAGE = re.compile(r"#\s*overage:\s*(.*)", re.IGNORECASE)


class Word:
    """One shell word. `dynamic` is set when the shell would expand part of
    it, such as `$VAR`, so its text here is not what the command sends."""

    def __init__(self):
        self.text, self.dynamic, self.started = "", False, False

    def add(self, text, dynamic=False):
        self.text += text
        self.dynamic = self.dynamic or dynamic
        self.started = True


def substitute_heredocs(command):
    """The command with each heredoc body lifted out into `bodies`.

    `$(cat <<'EOF' … EOF)` becomes a placeholder for its body, so a `--body`
    built that way reads as the body itself. A heredoc fed to the command's
    stdin becomes `<<` and a placeholder, for `--body-file -` to read.
    """
    bodies = []

    def lift(match):
        bodies.append(match.group(4) + "\n")
        # The rest of the opening line, such as `)"` or ` | gh …`, stays in
        # the command. The body moves to the placeholder.
        return f"<<{PLACEHOLDER}{len(bodies) - 1}{PLACEHOLDER}{match.group(3)}"

    command = HEREDOC.sub(lift, command)
    command = HEREDOC_SUBSTITUTION.sub(lambda m: f"{PLACEHOLDER}{m.group(1)}{PLACEHOLDER}", command)
    return command, bodies


def substitute_cats(command, cwd, bodies):
    """The command with each `$(cat file)` replaced by a placeholder for the
    file's text. A file that cannot be read stays as written, so the word
    that holds it reads as dynamic."""

    def read(match):
        text = read_file(match.group(2), cwd)
        if text is UNREADABLE:
            return match.group(0)
        bodies.append(text)
        return f"{PLACEHOLDER}{len(bodies) - 1}{PLACEHOLDER}"

    return CAT_SUBSTITUTION.sub(read, command)


def tokenize(command, bodies):
    """The command as a list of Word and operator strings, and the reason
    from an `# overage:` comment, if any.

    Quoting follows bash: single quotes keep everything, double quotes keep
    everything but `$`, backtick, and backslash escapes. Anything the shell
    would expand marks its word dynamic.
    """
    tokens, word, reason = [], Word(), None
    i, quote = 0, None

    def finish():
        nonlocal word
        if word.started:
            tokens.append(word)
        word = Word()

    while i < len(command):
        c = command[i]
        if c == PLACEHOLDER:
            end = command.index(PLACEHOLDER, i + 1)
            word.add(bodies[int(command[i + 1:end])])
            i = end + 1
            continue
        if quote == "'":
            if c == "'":
                quote = None
            else:
                word.add(c)
        elif quote == '"':
            if c == '"':
                quote = None
            elif c == "\\" and i + 1 < len(command) and command[i + 1] in '$`"\\\n':
                # A backslash before a newline joins the lines, as in bash.
                if command[i + 1] != "\n":
                    word.add(command[i + 1])
                i += 1
            elif c in "$`":
                word.add(c, dynamic=True)
            else:
                word.add(c)
        elif c in "'\"":
            quote = c
            word.started = True
        elif c == "\\" and i + 1 < len(command):
            # A backslash before a newline continues the command on the next
            # line. It is no word, so a multi-line command reads as one line.
            if command[i + 1] != "\n":
                word.add(command[i + 1])
            i += 1
        elif c == "#" and not word.started:
            end = command.find("\n", i)
            end = len(command) if end < 0 else end
            match = OVERAGE.match(command, i, end)
            if match and match.group(1).strip():
                reason = match.group(1).strip()
            i = end
            continue
        elif c in " \t":
            finish()
        elif c == "<" and command.startswith("<<" + PLACEHOLDER, i):
            finish()
            end = command.index(PLACEHOLDER, i + 3)
            tokens.append(("stdin", bodies[int(command[i + 3:end])]))
            i = end + 1
            continue
        elif any(command.startswith(op, i) for op in OPERATORS):
            finish()
            op = next(op for op in OPERATORS if command.startswith(op, i))
            tokens.append(op)
            i += len(op)
            continue
        elif c in "$`":
            word.add(c, dynamic=True)
        else:
            word.add(c)
        i += 1
    finish()
    return tokens, reason


def simple_commands(tokens):
    """Each simple command as (its words, the heredoc fed to its stdin)."""
    commands, words, stdin = [], [], UNREADABLE
    for token in tokens + [";"]:
        if isinstance(token, Word):
            words.append(token)
        elif isinstance(token, tuple):
            stdin = token[1]
        else:
            if words:
                commands.append((words, stdin))
            words, stdin = [], UNREADABLE
    return commands


def read_file(path, cwd):
    try:
        return (Path(cwd) / os.path.expanduser(path)).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return UNREADABLE


def literal_text(word):
    """The word's text, or UNREADABLE when the shell would expand part of it."""
    return UNREADABLE if word.dynamic else word.text


# --- Finding the posts ---------------------------------------------------------

# Each gh subcommand that posts, and the kind of post it makes.
SUBCOMMAND_KINDS = {
    ("pr", "create"): "PR body",
    ("pr", "edit"): "PR body",
    ("issue", "create"): "Issue body",
    ("issue", "edit"): "Issue body",
    ("pr", "comment"): "Issue or PR comment",
    ("issue", "comment"): "Issue or PR comment",
    ("pr", "review"): "Review summary",
}


def flag_value(args, i, long_name, short_name):
    """The value of the flag at args[i], and how many args it used, or None
    when args[i] is not that flag."""
    text = args[i].text
    if text in (long_name, short_name) and i + 1 < len(args):
        return args[i + 1], 2
    for prefix in (long_name + "=", short_name + "=" if short_name else None):
        if prefix and text.startswith(prefix) and not args[i].dynamic:
            word = Word()
            word.add(text[len(prefix):])
            return word, 1
    return None


def subcommand_posts(kind, args, cwd, stdin):
    """The bodies a `gh pr` or `gh issue` subcommand would post."""
    posts, i = [], 0
    while i < len(args):
        found = flag_value(args, i, "--body", "-b")
        if found:
            posts.append((kind, literal_text(found[0])))
            i += found[1]
            continue
        found = flag_value(args, i, "--body-file", "-F")
        if found:
            path = literal_text(found[0])
            if path == "-":
                posts.append((kind, stdin))
            else:
                posts.append((kind, path and read_file(path, cwd)))
            i += found[1]
            continue
        i += 1
    return posts


# gh api flags that take a value. Every other flag is a switch, so the first
# argument that is neither is the endpoint.
API_VALUE_FLAGS = {"-f", "--raw-field", "-F", "--field", "-X", "--method", "-H", "--header",
                   "--input", "-q", "--jq", "-t", "--template", "--hostname", "--cache",
                   "-p", "--preview"}
REPO = r"repos/[^/]+/[^/]+/"
# Each REST endpoint that posts, and the kind of post its `body` makes.
ENDPOINT_KINDS = [
    (re.compile(REPO + r"pulls/\d+/comments/\d+/replies"), "Thread reply"),
    (re.compile(REPO + r"pulls/\d+/comments"), "Inline review comment"),
    (re.compile(REPO + r"pulls/comments/\d+"), "Inline review comment"),
    (re.compile(REPO + r"pulls/\d+/reviews(?:/\d+(?:/events)?)?"), "Review summary"),
    (re.compile(REPO + r"issues/(?:\d+/comments|comments/\d+)"), "Issue or PR comment"),
    (re.compile(REPO + r"issues(?:/\d+)?"), "Issue body"),
    (re.compile(REPO + r"pulls(?:/\d+)?"), "PR body"),
]
# Each GraphQL mutation that posts, and the kind of post its body makes.
MUTATION_KINDS = {
    "createDiscussion": "Discussion post",
    "updateDiscussion": "Discussion post",
    "addDiscussionComment": "Discussion post",
    "updateDiscussionComment": "Discussion post",
    "addPullRequestReview": "Review summary",
    "submitPullRequestReview": "Review summary",
    "updatePullRequestReview": "Review summary",
    "addPullRequestReviewThread": "Inline review comment",
    "addPullRequestReviewComment": "Inline review comment",
    "addPullRequestReviewThreadReply": "Thread reply",
    "addComment": "Issue or PR comment",
    "updateIssueComment": "Issue or PR comment",
    "createIssue": "Issue body",
    "updateIssue": "Issue body",
    "createPullRequest": "PR body",
    "updatePullRequest": "PR body",
}
MUTATION = re.compile(r"\b(" + "|".join(MUTATION_KINDS) + r")\s*\(")
QUERY_BODY = re.compile(r'\bbody\s*:\s*(?:"""(.*?)"""|"((?:[^"\\]|\\.)*)"|\$(\w+))', re.DOTALL)


def api_posts(args, cwd, stdin):
    """The bodies a `gh api` call would post."""
    endpoint, method, fields, payload = None, None, {}, {}
    i = 0
    while i < len(args):
        text = args[i].text
        name, _, inline = text.partition("=")
        if name in API_VALUE_FLAGS and (inline or i + 1 < len(args)):
            if inline and args[i].dynamic:
                word = UNREADABLE
            elif inline:
                word = Word()
                word.add(inline)
            else:
                word = args[i + 1]
            step = 1 if inline else 2
            raw = word and literal_text(word)
            if name in ("-X", "--method"):
                method = (raw or "").upper()
            elif name == "--input":
                payload = read_payload(raw, cwd, stdin)
            elif name in ("-f", "--raw-field", "-F", "--field") and word:
                key, has_value, field = word.text.partition("=")
                if has_value:
                    if word.dynamic:
                        field = UNREADABLE
                    elif name in ("-F", "--field") and field.startswith("@"):
                        field = stdin if field == "@-" else read_file(field[1:], cwd)
                    fields.setdefault(key, []).append(field)
            i += step
            continue
        if endpoint is None and not text.startswith("-"):
            endpoint = literal_text(args[i])
        i += 1
    if not endpoint:
        return []
    method = method or ("POST" if fields or payload else "GET")
    if method in ("GET", "HEAD", "DELETE"):
        return []
    path = endpoint.lstrip("/").split("?", 1)[0]
    if path == "graphql":
        return graphql_posts(fields)
    kind = next((kind for pattern, kind in ENDPOINT_KINDS if pattern.fullmatch(path)), None)
    if kind is None:
        return []
    if kind == "Inline review comment" and "in_reply_to" in fields:
        kind = "Thread reply"
    bodies = fields.get("body", [])
    if "body" in payload:
        bodies = bodies + [payload["body"]]
    posts = [(kind, body) for body in bodies]
    posts += [("Inline review comment", body) for body in fields.get("comments[][body]", [])]
    return posts


def read_payload(path, cwd, stdin):
    """The JSON object `--input` sends, or an empty one if it cannot be read."""
    text = stdin if path == "-" else (path and read_file(path, cwd))
    try:
        payload = json.loads(text) if text else {}
    except ValueError:
        return {}
    if not isinstance(payload, dict) or not isinstance(payload.get("body"), (str, type(None))):
        return {}
    return payload


def graphql_posts(fields):
    """The bodies a GraphQL mutation would post, from the query's `body:`
    literals and the variables it passes as a body."""
    queries = [query for query in fields.get("query", []) if query is not UNREADABLE]
    posts = []
    for query in queries:
        mutation = MUTATION.search(query)
        if not mutation:
            continue
        kind = MUTATION_KINDS[mutation.group(1)]
        for block, string, variable in QUERY_BODY.findall(query):
            if variable:
                posts += [(kind, body) for body in fields.get(variable, [])]
            elif string:
                posts.append((kind, graphql_string(string)))
            else:
                posts.append((kind, block))
    return posts


def graphql_string(string):
    """A GraphQL string literal's text. Its escapes are JSON's."""
    try:
        return json.loads(f'"{string}"')
    except ValueError:
        return UNREADABLE


def gh_posts(words, cwd, stdin):
    """The (kind, body) pairs a `gh` command would post. A body is
    UNREADABLE when the hook cannot tell what it would say."""
    # Leading assignments, such as GH_REPO=x, set the environment only.
    while words and re.match(r"[A-Za-z_]\w*=", words[0].text):
        words = words[1:]
    if not words or Path(words[0].text).name != "gh":
        return []
    args = words[1:]
    if len(args) >= 2 and (args[0].text, args[1].text) in SUBCOMMAND_KINDS:
        return subcommand_posts(SUBCOMMAND_KINDS[(args[0].text, args[1].text)], args[2:], cwd, stdin)
    if args and args[0].text == "api":
        return api_posts(args[1:], cwd, stdin)
    return []


def posts_in(command, cwd):
    """Every post the command would make, and the reason from its
    `# overage:` comment, if any."""
    command, bodies = substitute_heredocs(command)
    command = substitute_cats(command, cwd, bodies)
    tokens, reason = tokenize(command, bodies)
    posts = []
    for words, stdin in simple_commands(tokens):
        posts.extend(gh_posts(words, cwd, stdin))
    return posts, reason


# --- Deciding ------------------------------------------------------------------

def over_budget(posts):
    """Each readable post over its budget, as (kind, words, budget)."""
    found = []
    for kind, body in posts:
        if body is UNREADABLE:
            continue
        count = measure(body)["words"]
        if count > BUDGETS[kind]:
            found.append((kind, count, BUDGETS[kind]))
    return found


def describe(overages):
    return "; ".join(f"this {kind} has {count} visible words, over its budget of {budget}"
                     for kind, count, budget in overages)


def deny(overages):
    return {
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"Not posted: {describe(overages)}. Run the scannable skill on the draft, and post "
            "its edited version. Four things stay visible: the outcome, what the reader must "
            "do, the reason behind a decision, and what could break. When the draft cannot fit "
            "without hiding one of them, rerun the same command with a final line "
            "`# overage: <what the extra words carry>`. That line asks the user to approve the "
            "overage in a permission prompt. It does not post."),
    }


def ask(overages, reason, cwd):
    # A log that cannot be written must not drop the ask. Without it the post
    # would go through the normal permission rules, unchecked.
    try:
        log(overages, reason, cwd)
    except OSError:
        pass
    return {
        "permissionDecision": "ask",
        "permissionDecisionReason": (
            f"Over budget: {describe(overages)}. The model's reason: {reason}. "
            "Approve to post it as written."),
    }


def log(overages, reason, cwd):
    """Append each overage to the local log. The log records the request for
    approval, because no hook sees whether the user then approved it."""
    state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    path = Path(state) / "scannable/overages.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    time = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with path.open("a", encoding="utf-8") as file:
        for kind, count, budget in overages:
            file.write(json.dumps({"time": time, "cwd": cwd, "kind": kind, "words": count,
                                   "budget": budget, "reason": reason}) + "\n")


def decide(event):
    if event.get("tool_name") != "Bash":
        return None
    command = (event.get("tool_input") or {}).get("command") or ""
    # Most Bash calls never mention gh, so they skip the parse.
    if not re.search(r"\bgh\b", command):
        return None
    cwd = event.get("cwd") or os.getcwd()
    posts, reason = posts_in(command, cwd)
    overages = over_budget(posts)
    if not overages:
        return None
    return ask(overages, reason, cwd) if reason else deny(overages)


def main():
    decision = decide(json.load(sys.stdin))
    if decision:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **decision}}))


if __name__ == "__main__":
    main()
