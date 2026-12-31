#!/usr/bin/env python3
"""PreToolUse hook for Bash: stop a GitHub post that is over its word budget.

The scannable skill edits a draft down to the budget for its kind, and skills
hand their drafts to it. Discussion posts and review summaries come from ad hoc
sessions, and no skill drafts them, so this hook is the backstop. ADR 0008
records why the budget is enforced rather than advised, and ADR 0010 why the
hook fails closed and exempts wayfinder posts.

It reads the body of each `gh` command that posts, measures its visible words
with the skill's own measure.py, and compares them to budgets.py:

- Broken <details> markup, which measure.py warns of: deny. An unclosed block
  hides every line after it, and the count leaves those lines out. Broken
  markup has no fair case, so no `# overage:` line turns this into an ask.
- Within budget, or a wayfinder post: no output, so the call goes through the
  normal permission rules. A wayfinder post opens its body with the line
  `<!-- wayfinder -->`, and carries no budget because agents read it.
- Over budget, or a body it cannot read: deny, and tell the model to run
  scannable first. A body it cannot read could be any length, so the hook
  fails closed. A silent pass would put an unchecked post on GitHub.
- Over budget or unreadable, with a `# overage: <reason>` comment in the
  command: ask. The
  user approves or declines the post in a permission prompt. The comment never
  lets a post through by itself. Guidance that the model can waive is the
  guidance that already failed. The reason goes to a local log, not into the
  post, because a note about length tells the reader nothing.

When the hook hits a bug, it exits non-zero. Claude Code reports that without
blocking the call, so a broken hook never stops a post.
"""

import itertools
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

# A body the hook cannot read, or no heredoc on stdin.
UNREADABLE = None


# --- Reading the command -----------------------------------------------------

# Stands in for text the shell would substitute: a heredoc's body, or the
# contents of `$(cat file)`. It cannot occur in a real command.
PLACEHOLDER = "\x00"
# Marks where a word holds a file's contents. The file is read only when the
# word is used, because an earlier command in the call may write it or `cd`.
FILE_MARK = re.compile("\x01(\\d+)\x01")
# Bash ends a heredoc only at a line that is exactly its delimiter. `<<-`
# also strips leading tabs, so only that form allows them.
HEREDOC = re.compile(r"<<(-)?[ \t]*(['\"]?)([A-Za-z_]\w*)\2([^\n]*)\n(.*?)\n(?(1)\t*)\3(?=\n|$)", re.DOTALL)
CAT_SUBSTITUTION = re.compile(r"\$\(\s*(?:cat\s+|<\s*)(['\"]?)([^\s'\"()$`]+)\1\s*\)")
HEREDOC_SUBSTITUTION = re.compile(rf"\$\(\s*cat\s*<<{PLACEHOLDER}(\d+){PLACEHOLDER}\s*\)")
# GitHub refuses a body over 65,536 characters, so a larger file can never
# post. The hook skips it rather than load a log it has no reason to read.
MAX_BODY_BYTES = 1024 * 1024
# Each `case` arm ends at one of these. The longest comes first, so `;;&`
# does not read as `;;` and `&`.
ARM_ENDS = (";;&", ";;", ";&")
OPERATORS = ("&&", "||") + ARM_ENDS + (";", "|&", "|", "&", "\n", "(", ")")
# `|&` pipes stderr too, so it feeds the next command like `|`.
PIPES = ("|", "|&")
# A command after one of these runs only when the command before it succeeds,
# or only when it fails.
GUARDS = ("&&", "||")
OVERAGE = re.compile(r"#\s*overage:\s*(.*)", re.IGNORECASE)
REDIRECT = re.compile(r"(\d*)(>>|>\||>|<)(.*)", re.DOTALL)


# Words the shell reads as syntax, not as a command name, when they lead a
# command: `do` in `do gh …`, or `fi` after a branch.
RESERVED_WORDS = {"do", "done", "then", "else", "elif", "if", "fi", "for", "select", "while",
                  "until", "case", "esac", "function", "!", "{", "}", "time"}
# The words that open a block, and the closer that ends each one.
OPENERS = {"if", "while", "until", "for", "select", "case", "{", "("}
LOOPS = {"while", "until", "for", "select"}
CLOSERS = {"fi": {"if"}, "done": LOOPS, "esac": {"case"}, "}": {"{"}, ")": {"("}}
# A block after one of these may not run, or another block replaces it. A
# `case` opens its first arm, and each arm end opens the next.
BRANCHES = {"then", "elif", "else", "do", *ARM_ENDS}
BLOCK_WORDS = OPENERS | BRANCHES | set(CLOSERS)
# Operators that open, divide, or close a block, as a reserved word does.
BLOCK_OPERATORS = ("(", ")", *ARM_ENDS)
# Marks a function definition, from `function f` or `f ()`. The body runs only
# when the function is called, if ever, so the block after it may not run.
FUNCTION = "function"


class Word:
    """One shell word. `dynamic` is set when the shell would expand part of
    it, such as `$VAR`, so its text here is not what the command sends.
    `quoted` is set when it starts with a quote, so `">"` is no redirect."""

    def __init__(self):
        self.text, self.dynamic, self.started, self.quoted = "", False, False, False

    def add(self, text, dynamic=False):
        self.text += text
        self.dynamic = self.dynamic or dynamic
        self.started = True


class FileRef:
    """A `$(cat file)`, read when its word is used."""

    def __init__(self, path):
        self.path = path


class Command:
    """One simple command: its words, the file it reads stdin from, the
    heredoc on its stdin, and the files its output goes to.

    `piped` is set when a pipe feeds it from the command before. `guarded`
    is set when `&&` or `||` comes before it, so it may not run. `continues`
    is set when it runs only if the command before it does: after a pipe, or
    after the `)` of a `$(…)` inside its own words."""

    def __init__(self, words, heredoc=UNREADABLE, piped=False, guarded=False, keywords=(),
                 continues=False):
        self.words, self.heredoc, self.stdin_path, self.outputs = [], heredoc, None, []
        self.piped, self.guarded, self.continues = piped, guarded, continues
        # The words and operators before the command that open, divide, or
        # close a block.
        self.keywords = list(keywords)
        i = 0
        while i < len(words):
            word = words[i]
            redirect = None if word.quoted or word.dynamic else REDIRECT.fullmatch(word.text)
            if not redirect or redirect.group(3).startswith("&"):
                self.words.append(word)
                i += 1
                continue
            target = redirect.group(3)
            if target:
                target_word = Word()
                target_word.add(target)
            elif i + 1 < len(words):
                target_word = words[i + 1]
                i += 1
            else:
                break
            if redirect.group(2) == "<":
                self.stdin_path = target_word
            else:
                self.outputs.append((target_word, redirect.group(2) == ">>"))
            i += 1
        # Leading assignments, such as GH_REPO=x, set the environment only.
        # Skip a reserved word too, such as a loop's `do`. Then the `cat` in
        # `do cat > b.md` and the gh in `do gh …` read as the command.
        while self.words and not self.words[0].quoted and (
                self.words[0].text in RESERVED_WORDS
                or re.match(r"[A-Za-z_]\w*=", self.words[0].text)):
            if self.words[0].text == FUNCTION:
                # Skip the function's name too, so a `{` after it reads as
                # a reserved word.
                self.keywords.append(FUNCTION)
                self.words = self.words[2:]
                continue
            if self.words[0].text in BLOCK_WORDS:
                self.keywords.append(self.words[0].text)
            self.words = self.words[1:]

    @property
    def name(self):
        return Path(self.words[0].text).name if self.words else ""


class Block:
    """A block of the call, such as a loop body or an `if` branch, and the
    files its commands wrote. `conditional` is set when the block may not
    run, so its writes are unreadable once it closes."""

    def __init__(self, keyword, conditional, guarded=False):
        self.keyword, self.conditional, self.writes = keyword, conditional, {}
        # Set when a guard came before the block. The guard covers the rest
        # of the pipeline after the block closes, as in `x && { …; } | tee f`.
        self.guarded = guarded
        # For a loop, its place in the order the call opens loops.
        self.loop = None


class LoopEffects:
    """What one pass of a loop leaves for the next pass to read: the files it
    writes, whether it writes a file the hook cannot name, and whether it
    ends in a directory other than the one it started in."""

    def __init__(self, start):
        self.paths, self.unknown_write, self.moved, self.start = set(), False, False, start


class Shell:
    """What the hook knows of the shell as the call runs, one command at a
    time: the directory it is in, and the files earlier commands wrote.

    A read sees a write made in its own block or an enclosing one. A branch
    sees no write from the branch it replaces.

    A loop's next pass reads what its last pass wrote, even when the write
    comes after the read. `loop_effects` holds each loop's LoopEffects from
    an earlier run over the same call, and this run applies them as the loop
    opens. This run records its own in `self.loop_effects`."""

    def __init__(self, cwd, bodies, loop_effects=None):
        self.cwd, self.bodies, self.blocks = cwd, bodies, [Block(None, False)]
        self.unknown_write = False
        # Set between a function's name and its body.
        self.defining = False
        self.seeds, self.loop_effects = loop_effects, []
        # Whether the command just entered may not run, and whether the
        # pipeline it belongs to may not.
        self.guarded = self.pipeline_guarded = False

    def enter(self, command):
        """Open, divide, or close the blocks the command's leading words name.
        A guard before the command guards the first block it opens, as the
        `if` in `x && if …`."""
        guarded = command.guarded or (command.continues and self.pipeline_guarded)
        for keyword in command.keywords:
            if keyword == FUNCTION:
                self.defining = True
                continue
            # The `)` after a case pattern, as in `a)`, closes no subshell.
            if keyword == ")" and self.blocks[-1].keyword != "(":
                continue
            if keyword in CLOSERS:
                # The guard after a closer is the one its block opened with.
                block = self.close(CLOSERS[keyword], through=True)
                guarded = bool(block and block.guarded)
                continue
            if keyword in ("elif", "else"):
                self.close({"if"}, through=False)
            elif keyword in ARM_ENDS:
                self.close({"case"}, through=False)
            block = Block(keyword, guarded or self.defining or keyword in BRANCHES, guarded)
            self.blocks.append(block)
            if keyword in LOOPS:
                self.open_loop(block)
            if keyword == "case":
                self.blocks.append(Block(";;", True))
            guarded = self.defining = False
        self.guarded = self.pipeline_guarded = guarded

    def open_loop(self, block):
        """Number the loop, and apply what its passes leave for the next."""
        block.loop = len(self.loop_effects)
        self.loop_effects.append(LoopEffects(self.cwd))
        if not self.seeds:
            return
        effects = self.seeds[block.loop]
        for path in effects.paths:
            block.writes[path] = UNREADABLE
        self.unknown_write = self.unknown_write or effects.unknown_write
        if effects.moved:
            self.cwd = None

    def open_loops(self):
        """The LoopEffects of each loop the current command runs in."""
        return [self.loop_effects[block.loop] for block in self.blocks if block.loop is not None]

    def close(self, openers, through):
        """Find the nearest block that one of `openers` opened. Close every
        block above it, and that block too when `through` is set. With no such
        block open, close nothing: a stray closer is a syntax error. Return
        the last block closed."""
        index = next((i for i in range(len(self.blocks) - 1, 0, -1)
                      if self.blocks[i].keyword in openers), None)
        block = None
        while index is not None and len(self.blocks) > (index if through else index + 1):
            block = self.blocks.pop()
            if block.loop is not None:
                # The next pass starts where this one ended.
                effects = self.loop_effects[block.loop]
                effects.moved = self.cwd != effects.start
            for path, text in block.writes.items():
                self.blocks[-1].writes[path] = UNREADABLE if block.conditional else text
        return block

    def block_that_wrote(self, path):
        """The block that holds the latest write to the path, if any."""
        return next((block for block in reversed(self.blocks) if path in block.writes), None)

    def path(self, path):
        """The absolute path, or None when the shell's directory is unknown."""
        path = os.path.expanduser(path)
        if not os.path.isabs(path):
            if self.cwd is None:
                return None
            path = os.path.join(self.cwd, path)
        return os.path.normpath(path)

    def read(self, path):
        """A file's text as the command would see it. A file an earlier command
        wrote holds what that command wrote, not what is on disk now."""
        if path is UNREADABLE or self.unknown_write:
            return UNREADABLE
        path = self.path(path)
        if path is None:
            return UNREADABLE
        block = self.block_that_wrote(path)
        if block:
            return block.writes[path]
        try:
            # Only a regular file is safe to open: a FIFO or a device such as
            # /dev/zero blocks or never ends, and the hook would hang.
            if not os.path.isfile(path) or os.path.getsize(path) > MAX_BODY_BYTES:
                return UNREADABLE
            return Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return UNREADABLE

    def text(self, word):
        """The word's text with any file read in, or UNREADABLE when the shell
        would expand part of it."""
        return UNREADABLE if word.dynamic else self.resolve(word.text)

    def resolve(self, text):
        """Text with each file mark replaced by the file's contents."""
        unreadable = False

        def read(match):
            nonlocal unreadable
            content = self.read(self.bodies[int(match.group(1))].path)
            unreadable = unreadable or content is UNREADABLE
            return content or ""

        text = FILE_MARK.sub(read, text)
        return UNREADABLE if unreadable else text

    def run(self, command, piped_from):
        """Track the effects of a command on what later commands read, and
        return the text it sends to a pipe, if the hook can tell."""
        if command.name in ("cd", "pushd") and not command.outputs:
            target = command.words[1] if len(command.words) > 1 else None
            if target is None:
                self.cwd = os.path.expanduser("~")
            elif target.dynamic or target.text == "-":
                self.cwd = None
            else:
                self.cwd = self.path(target.text)
            return UNREADABLE
        output = self.output(command, piped_from)
        targets = list(command.outputs)
        if command.name == "tee":
            targets += [(word, False) for word in command.words[1:] if not word.text.startswith("-")]
        for target, append in targets:
            path = None if target.dynamic else self.path(target.text)
            if path is None:
                self.unknown_write = True
                for effects in self.open_loops():
                    effects.unknown_write = True
            else:
                # A guarded command may not run, so the file may hold either
                # body. A guard before a reserved word guards its block instead.
                self.blocks[-1].writes[path] = UNREADABLE if append or self.guarded else output
                for effects in self.open_loops():
                    effects.paths.add(path)
        return output

    def output(self, command, piped_from):
        """What a `cat` would print: its heredoc, its stdin, or its file. Any
        other command prints something the hook cannot know."""
        if command.name != "cat":
            return UNREADABLE
        args = command.words[1:]
        if not args or (len(args) == 1 and args[0].text == "-" and not args[0].dynamic):
            return self.stdin(command, piped_from)
        if len(args) == 1:
            return self.read(self.text(args[0]))
        return UNREADABLE

    def stdin(self, command, piped_from):
        if command.heredoc is not UNREADABLE:
            return command.heredoc
        if command.stdin_path is not None:
            return self.read(self.text(command.stdin_path))
        return piped_from


def substitute_heredocs(command):
    """The command with each heredoc body lifted out into `bodies`.

    `$(cat <<'EOF' … EOF)` becomes a placeholder for its body, so a `--body`
    built that way reads as the body itself. A heredoc fed to the command's
    stdin becomes `<<` and a placeholder, for `--body-file -` to read.
    """
    bodies = []

    def lift(match):
        body = match.group(5)
        if match.group(1):
            body = re.sub(r"(?m)^\t+", "", body)
        bodies.append(body + "\n")
        # The rest of the opening line, such as `)"` or ` | gh …`, stays in
        # the command. The body moves to the placeholder.
        return f"<<{PLACEHOLDER}{len(bodies) - 1}{PLACEHOLDER}{match.group(4)}"

    command = HEREDOC.sub(lift, command)
    command = HEREDOC_SUBSTITUTION.sub(lambda m: f"{PLACEHOLDER}{m.group(1)}{PLACEHOLDER}", command)
    return command, bodies


def substitute_cats(command, bodies):
    """The command with each `$(cat file)` replaced by a placeholder for a
    FileRef, read later through the Shell."""

    def mark(match):
        bodies.append(FileRef(match.group(2)))
        return f"{PLACEHOLDER}{len(bodies) - 1}{PLACEHOLDER}"

    return CAT_SUBSTITUTION.sub(mark, command)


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
            n = int(command[i + 1:end])
            word.add(f"\x01{n}\x01" if isinstance(bodies[n], FileRef) else bodies[n])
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
            word.quoted = word.quoted or not word.started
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
        elif c == "&" and word.started and not word.quoted and word.text[-1:] in "<>":
            # `2>&1` duplicates a descriptor. It ends no command.
            word.add(c)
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
    """Each simple command in order. A block operator, such as `(`, comes as
    a command with no words that holds it as its keyword."""
    commands, words, heredoc, piped, guarded = [], [], UNREADABLE, False, False
    # The operator before the next command, when that command continues the
    # one before: a pipe, or the `)` that ends a `$(…)`.
    joined_by = None
    for token in tokens + [";"]:
        if isinstance(token, Word):
            words.append(token)
        elif isinstance(token, tuple):
            heredoc = token[1]
        elif token == "\n" and not words:
            # A line break straight after `|`, `&&`, or another line break
            # ends no command, so a pipe at the end of a line still feeds
            # the command on the next one. After a `)` it ends the command.
            if joined_by == ")":
                joined_by = None
            continue
        else:
            continues = joined_by is not None
            if words:
                commands.append(Command(words, heredoc, piped, guarded, continues=continues))
                continues = False
            if token == ")" and not words and function_name(commands):
                # `f ()` defines a function.
                commands[-1] = Command([], keywords=[FUNCTION])
            elif token in BLOCK_OPERATORS:
                # A guard before `(` guards the subshell. A guard before `)`
                # ends with the subshell, as in `$(a || true)`.
                commands.append(Command([], guarded=guarded and token == "(", keywords=[token],
                                        continues=continues))
            piped = token in PIPES and bool(words)
            guarded = token in GUARDS
            joined_by = token if token in PIPES or token == ")" else None
            words, heredoc = [], UNREADABLE
    return commands


def function_name(commands):
    """Whether the last command is the `(` of an empty `()` that follows a
    function's name. `f ()` and `then f ()` have one plain word before it,
    and `function f ()` has none. An empty array, as in `labels=()`, has
    neither."""
    if len(commands) < 2 or commands[-1].keywords != ["("]:
        return False
    before = commands[-2]
    if before.keywords[-1:] == [FUNCTION] and not before.words:
        return True
    return (len(before.words) == 1 and not before.words[0].dynamic
            and not before.outputs and before.stdin_path is None)


# --- Finding the posts ---------------------------------------------------------

# Each gh subcommand that posts, and the kind of post it makes. An edit to an
# issue body is left out: editing old posts is out of scope (#116), and a
# checkbox ticked in a long epic must not be stopped.
SUBCOMMAND_KINDS = {
    ("pr", "create"): "PR body",
    ("pr", "edit"): "PR body",
    ("issue", "create"): "Issue body",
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


def subcommand_posts(kind, args, shell, stdin):
    """The bodies a `gh pr` or `gh issue` subcommand would post."""
    posts, i = [], 0
    while i < len(args):
        found = flag_value(args, i, "--body", "-b")
        if found:
            posts.append((kind, shell.text(found[0])))
            i += found[1]
            continue
        found = flag_value(args, i, "--body-file", "-F")
        if found:
            path = shell.text(found[0])
            posts.append((kind, stdin if path == "-" else shell.read(path)))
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
# Each REST endpoint that posts, and the kind of post its `body` makes. A PATCH
# to an issue is an edit of an old post, so `issues` matches only the create.
ENDPOINT_KINDS = [
    (re.compile(REPO + r"pulls/\d+/comments/\d+/replies"), "Thread reply"),
    (re.compile(REPO + r"pulls/\d+/comments"), "Inline review comment"),
    (re.compile(REPO + r"pulls/comments/\d+"), "Inline review comment"),
    (re.compile(REPO + r"pulls/\d+/reviews(?:/\d+(?:/events)?)?"), "Review summary"),
    (re.compile(REPO + r"issues/(?:\d+/comments|comments/\d+)"), "Issue or PR comment"),
    (re.compile(REPO + r"issues"), "Issue body"),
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
    "createPullRequest": "PR body",
    "updatePullRequest": "PR body",
}
MUTATION = re.compile(r"\b(" + "|".join(MUTATION_KINDS) + r")\s*\(")
QUERY_BODY = re.compile(r'\bbody\s*:\s*(?:"""(.*?)"""|"((?:[^"\\]|\\.)*)"|\$(\w+))', re.DOTALL)


def api_posts(args, shell, stdin):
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
            raw = word and shell.text(word)
            if name in ("-X", "--method"):
                method = (raw or "").upper()
            elif name == "--input":
                payload = read_payload(stdin if raw == "-" else shell.read(raw))
            elif name in ("-f", "--raw-field", "-F", "--field") and word:
                key, has_value, field = word.text.partition("=")
                if has_value:
                    if word.dynamic:
                        field = UNREADABLE
                    elif name in ("-F", "--field") and field.startswith("@"):
                        field = stdin if field == "@-" else shell.read(shell.resolve(field[1:]))
                    else:
                        field = shell.resolve(field)
                    fields.setdefault(key, []).append(field)
            i += step
            continue
        if endpoint is None and not text.startswith("-"):
            endpoint = endpoint_paths(args[i], shell)
        i += 1
    if not endpoint:
        return []
    method = method or ("POST" if fields or payload else "GET")
    if method in ("GET", "HEAD", "DELETE"):
        return []
    if "graphql" in endpoint:
        return graphql_posts(fields)
    kind = next((kind for path in endpoint for pattern, kind in ENDPOINT_KINDS
                 if pattern.fullmatch(path)), None)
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


# A shell variable in an endpoint, such as the `$N` of `issues/$N/comments`.
VARIABLE = re.compile(r"\$(?:\w+|\{\w+\})")


def endpoint_paths(word, shell):
    """The paths the endpoint could be, each without its query string.

    An agent looping over issues puts the number in a variable, and the kind
    of post still shows in the rest of the path. A variable stands for one
    segment, or two for an `owner/name` repo. An endpoint that is all variable
    could name any endpoint, so it gives no path."""
    if not word.dynamic:
        texts = [shell.text(word)]
    else:
        literals = VARIABLE.split(word.text)
        if any("$" in part or "`" in part for part in literals) or not "".join(literals).strip("/"):
            return []
        texts = []
        for fills in itertools.product(("1", "1/1"), repeat=len(literals) - 1):
            texts.append(literals[0] + "".join(f + part for f, part in zip(fills, literals[1:])))
    return [text.lstrip("/").split("?", 1)[0] for text in texts if text is not UNREADABLE]


def read_payload(text):
    """The JSON object `--input` sends. An unreadable file counts as an
    unreadable body. Text without a JSON object that holds a string body sends
    no body."""
    if text is UNREADABLE:
        return {"body": UNREADABLE}
    try:
        payload = json.loads(text) if text else {}
    except ValueError:
        return {}
    if not isinstance(payload, dict) or not isinstance(payload.get("body"), (str, type(None))):
        return {}
    # A null body, as in an approval, sends no text. UNREADABLE is also None,
    # so a null left in place would read as a body the hook cannot read.
    if payload.get("body") is None:
        payload.pop("body", None)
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


def gh_posts(command, shell, stdin):
    """The (kind, body) pairs a `gh` command would post. A body is
    UNREADABLE when the hook cannot tell what it would say."""
    words = command.words
    if not words or Path(words[0].text).name != "gh":
        return []
    args = words[1:]
    # A repo flag may come before the subcommand.
    while args and (args[0].text in ("-R", "--repo") or args[0].text.startswith("--repo=")):
        args = args[2:] if args[0].text in ("-R", "--repo") else args[1:]
    if len(args) >= 2 and (args[0].text, args[1].text) in SUBCOMMAND_KINDS:
        return subcommand_posts(SUBCOMMAND_KINDS[(args[0].text, args[1].text)], args[2:], shell, stdin)
    if args and args[0].text == "api":
        return api_posts(args[1:], shell, stdin)
    return []


def posts_in(command, cwd):
    """Every post the command would make, and the reason from its
    `# overage:` comment, if any."""
    command, bodies = substitute_heredocs(command)
    command = substitute_cats(command, bodies)
    tokens, reason = tokenize(command, bodies)
    commands = simple_commands(tokens)
    # The first run finds what each loop's pass leaves, for the second to read.
    first = Shell(cwd, bodies)
    follow(commands, first)
    return follow(commands, Shell(cwd, bodies, first.loop_effects)), reason


def follow(commands, shell):
    """Run the commands through the shell, and return the posts they make."""
    posts, piped_output = [], UNREADABLE
    for command in commands:
        shell.enter(command)
        stdin = shell.stdin(command, piped_output if command.piped else UNREADABLE)
        posts.extend(gh_posts(command, shell, stdin))
        piped_output = shell.run(command, piped_output if command.piped else UNREADABLE)
    return posts


# --- Deciding ------------------------------------------------------------------

# Opens a wayfinder post. The marker must open the body, so a post that only
# quotes it keeps its budget.
WAYFINDER = re.compile(r"[ \t]*<!--[ \t]*wayfinder[ \t]*-->[ \t]*(?:\n|$)")


def broken_markup(posts):
    """Each readable post's markup warnings, as (kind, warning)."""
    return [(kind, warning) for kind, body in posts if body is not UNREADABLE
            for warning in measure(body)["warnings"]]


def deny_markup(broken):
    warnings = "; ".join(f"this {kind} has {warning}" for kind, warning in broken)
    return {
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"Not posted: {warnings}. An unclosed <details> hides every line after it, and "
            "a stray </details> renders as text. Fix the markup and rerun the command. An "
            "`# overage:` line cannot override this."),
    }


def budget_stops(posts):
    """Each post the budget stops, as (kind, words, budget). Words is
    UNREADABLE for a body the hook cannot read."""
    found = []
    for kind, body in posts:
        if body is UNREADABLE:
            found.append((kind, UNREADABLE, BUDGETS[kind]))
            continue
        if WAYFINDER.match(body):
            continue
        count = measure(body)["words"]
        if count > BUDGETS[kind]:
            found.append((kind, count, BUDGETS[kind]))
    return found


def describe(found):
    return "; ".join(
        f"the hook cannot read this {kind}, so cannot check it against its budget of "
        f"{budget}" if count is UNREADABLE
        else f"this {kind} has {count} visible words, over its budget of {budget}"
        for kind, count, budget in found)


def deny(found):
    unreadable = ""
    if any(count is UNREADABLE for _, count, _ in found):
        unreadable = (
            " Save each body to a regular file that exists, and name it by a literal path, "
            "such as `--body-file /tmp/post.md`, not through a variable. Write the file with "
            "`cat` and a heredoc, or with the Write tool. When the body must stay unreadable, "
            "rerun the same command with a final line `# overage: <why the hook cannot read "
            "it>`.")
    return {
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"Not posted: {describe(found)}.{unreadable} Run the scannable skill on each draft, "
            "and post its edited version. These things stay visible: the outcome, what the "
            "reader must do, the reason behind a decision, what could break, and the problem, in "
            "a PR body that states one. When a draft cannot fit without hiding one of them, rerun "
            "the same command with a final line `# overage: <what the extra words carry>`. That "
            "line asks the user to approve the post in a permission prompt. It does not post."),
    }


def ask(found, reason, cwd):
    # A log that cannot be written must not drop the ask. Without it the post
    # would go through the normal permission rules, unchecked.
    try:
        log(found, reason, cwd)
    except OSError:
        pass
    return {
        "permissionDecision": "ask",
        "permissionDecisionReason": (
            f"Needs approval: {describe(found)}. The model's reason: {reason}. "
            "Approve to post it as written."),
    }


def log(found, reason, cwd):
    """Append each stopped post to the local log. The log records the request
    for approval, because no hook sees whether the user then approved it. An
    unreadable body logs its words as null."""
    state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    path = Path(state) / "scannable/overages.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    time = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with path.open("a", encoding="utf-8") as file:
        for kind, count, budget in found:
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
    # Checked first, so no `# overage:` line can turn it into an ask.
    broken = broken_markup(posts)
    if broken:
        return deny_markup(broken)
    found = budget_stops(posts)
    if not found:
        return None
    return ask(found, reason, cwd) if reason else deny(found)


def main():
    decision = decide(json.load(sys.stdin))
    if decision:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **decision}}))


if __name__ == "__main__":
    main()
