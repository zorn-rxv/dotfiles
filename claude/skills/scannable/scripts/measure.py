#!/usr/bin/env python3
"""Measure a Markdown draft the way its reader meets it.

Usage: measure.py [path]   (reads stdin when no path is given)

Prints one `key: value` line each for the visible word count, the estimated
reading time, and the pictures, tables, and code blocks the reader sees. A
budget is set in visible words, so `words` is the number an edit aims at.

Text inside <details> stays hidden until the reader opens it, so nothing
inside counts except the <summary> line of a top-level block. A picture,
table, or code block inside it adds no reading time.
"""

import re
import sys

WORDS_PER_MINUTE = 150
# Seconds a reader spends on each element, on top of its words. They are
# guesses, to tune against real posts.
SECONDS_PER_PICTURE = 12
SECONDS_PER_TABLE = 10
SECONDS_PER_CODE_BLOCK = 10

# A word is a whitespace-separated token with a letter or a digit in it, so
# an em dash, a bullet marker, or a table pipe is not one.
HAS_WORD_CHAR = re.compile(r"\w")
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
IMG_TAG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# An HTML tag renders as nothing, or as a picture, so its attributes are not
# words. Text between tags, such as a <summary> line, stays.
TAG = re.compile(r"</?[A-Za-z][^>]*>")
COMMENT = re.compile(r"<!--.*?(-->|\Z)", re.DOTALL)
# A fence opens with three or more backticks or tildes, indented at most three
# spaces, and closes with a run of the same character at least as long. Only
# fenced code counts as code: GitHub posts rarely indent code four spaces, and
# an indented list paragraph would look the same.
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
FENCE_CLOSE = re.compile(r" {0,3}(`{3,}|~{3,})\s*")
# Each fenced block becomes this line. The block is counted only after
# drop_details runs, so a block inside <details> adds nothing.
CODE_MARK = "\x00"
# The row under a table's header, such as `| --- | :---: |`. The row needs a
# pipe, because a bare `---` is a thematic break.
TABLE_DELIMITER = re.compile(r"\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*")
# A code span, closed by a backtick run of the same length. It cannot cross a
# blank line, because a paragraph ends there.
INLINE_CODE = re.compile(r"(`+)((?:(?!\n\s*\n).)+?)(?<!`)\1(?!`)", re.DOTALL)
# Inside a code span, markup renders as text. Removing these characters keeps
# a span such as `<details>` from opening a block that hides the rest.
MARKUP_CHAR = re.compile(r"[<>!\[\]]")
DETAILS_PART = re.compile(
    r"<details\b[^>]*>|</details\s*>|<summary\b[^>]*>(.*?)</summary\s*>",
    re.DOTALL | re.IGNORECASE)


def mark_fences(draft):
    """The draft with each fenced code block replaced by one CODE_MARK line.

    An unclosed fence runs to the end of the draft, as it renders on GitHub.
    """
    lines, fence = [], None
    for line in draft.splitlines():
        if fence is None:
            opener = FENCE.match(line)
            if opener:
                fence = opener.group(1)
                lines.append(CODE_MARK)
            else:
                lines.append(line)
        else:
            closer = FENCE_CLOSE.fullmatch(line)
            if closer and closer.group(1)[0] == fence[0] and len(closer.group(1)) >= len(fence):
                fence = None
    return "\n".join(lines)


def drop_details(text):
    """The text with each top-level <details> reduced to its <summary>.

    A collapsed block shows only its summary, so a nested block, summary and
    all, is hidden with the rest. An unclosed block hides to the end.
    """
    kept, depth, start, shown_summary = [], 0, 0, False
    for part in DETAILS_PART.finditer(text):
        if depth == 0:
            kept.append(text[start:part.start()])
        tag = part.group(0).lower()
        if tag.startswith("<details"):
            if depth == 0:
                shown_summary = False
            depth += 1
        elif tag.startswith("</details"):
            depth = max(depth - 1, 0)
        elif depth == 1 and not shown_summary:
            kept.append(f" {part.group(1)} ")
            shown_summary = True
        elif depth == 0:
            kept.append(part.group(1))
        start = part.end()
    if depth == 0:
        kept.append(text[start:])
    return "".join(kept)


def disarm_inline_code(text):
    return INLINE_CODE.sub(
        lambda span: span.group(1) + MARKUP_CHAR.sub("", span.group(2)) + span.group(1), text)


def count_tables(text):
    lines = text.splitlines()
    return sum(1 for above, line in zip(lines, lines[1:])
               if "|" in above and "|" in line and TABLE_DELIMITER.fullmatch(line))


def measure(draft):
    text = drop_details(COMMENT.sub(" ", disarm_inline_code(mark_fences(draft))))
    pictures = len(IMAGE.findall(text)) + len(IMG_TAG.findall(text))
    tables = count_tables(text)
    code_blocks = text.count(CODE_MARK)

    text = IMAGE.sub(" ", text)
    text = LINK.sub(r"\1", text)
    text = TAG.sub(" ", text)
    words = sum(1 for token in text.split() if HAS_WORD_CHAR.search(token))

    seconds = round(words * 60 / WORDS_PER_MINUTE
                    + pictures * SECONDS_PER_PICTURE
                    + tables * SECONDS_PER_TABLE
                    + code_blocks * SECONDS_PER_CODE_BLOCK)
    return {"words": words, "reading": reading_time(seconds),
            "pictures": pictures, "tables": tables, "code blocks": code_blocks}


def reading_time(seconds):
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes}m {seconds}s" if minutes else f"{seconds}s"


def main(argv):
    draft = open(argv[1], encoding="utf-8").read() if len(argv) > 1 else sys.stdin.read()
    for key, value in measure(draft).items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main(sys.argv)
