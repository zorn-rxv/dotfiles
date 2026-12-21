#!/usr/bin/env python3
"""Measure a Markdown draft the way its reader meets it.

Usage: measure.py [path]   (reads stdin when no path is given)

Prints one `key: value` line each for the visible word count, the estimated
reading time, and the pictures, tables, and code blocks the reader sees. A
budget is set in visible words, so `words` is the number an edit aims at.
After those lines, it prints one `warning: ...` line for each kind of broken
<details> markup it finds, and nothing when the markup is sound.

Text inside a collapsed <details> stays hidden until the reader opens it, so
nothing inside counts except its <summary> line, and a picture, table, or code
block inside adds no reading time. A <details open> block is shown to every
reader, so its body counts.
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
# A list marker and a task checkbox hold digits or letters but are not words.
LIST_MARKER = re.compile(r"^[ \t>]*(?:\d{1,9}[.)]|[-*+])[ \t]+(?:\[[ xX]\][ \t]+)?", re.MULTILINE)
# A `<` after an odd run of backslashes is escaped and renders as itself, so
# it starts no tag. An even run is literal backslashes before a real tag.
ESCAPED_LT = re.compile(r"(?<!\\)((?:\\\\)*)\\<")
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
IMG_TAG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# An HTML tag renders as nothing, or as a picture, so its attributes are not
# words. Text between tags, such as a <summary> line, stays.
TAG = re.compile(r"</?[A-Za-z][^>]*>")
# A line that starts an HTML comment block. The block runs to the line that
# holds `-->`, and no fence opens inside it.
COMMENT_BLOCK = re.compile(r"[ \t]*<!--")
# A fence opens with three or more backticks or tildes, and closes with a run
# of the same character at least as long. It may open at any indent, because a
# fence nested in a list item is indented four spaces or more. A closer sits
# within three spaces of its opener's indent, so a deeper closer is code inside
# the block. Only fenced
# code counts as code: GitHub posts rarely indent code four spaces, and an
# indented list paragraph would look the same.
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
FENCE_CLOSE = re.compile(r"[ \t]*(`{3,}|~{3,})\s*")
# Each fenced block becomes this line. The block is counted only after
# drop_details runs, so a block inside <details> adds nothing.
CODE_MARK = "\x00"
# The row under a table's header, such as `| --- | :---: |`. The row needs a
# pipe, because a bare `---` is a thematic break.
TABLE_DELIMITER = re.compile(r"\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*")
# Whichever of a code span and an HTML comment starts first wins, so the two
# are found in one left-to-right pass.
SPAN_OR_COMMENT = re.compile(r"`+|<!--")
TRAILING_BACKSLASHES = re.compile(r"\\*\Z")
BLANK_LINE = re.compile(r"\n[ \t]*\n")
# Inside a code span, markup renders as text. Removing these characters keeps
# a span such as `<details>` from opening a block that hides the rest.
MARKUP_CHAR = re.compile(r"[<>!\[\]]")
OPEN_ATTRIBUTE = re.compile(r"\sopen(?=[\s=>/])", re.IGNORECASE)
DETAILS_PART = re.compile(
    r"<details\b[^>]*>|</details\s*>|<summary\b[^>]*>(.*?)</summary\s*>",
    re.DOTALL | re.IGNORECASE)


def mark_fences(draft):
    """The draft with each fenced code block replaced by one CODE_MARK line.

    An unclosed fence runs to the end of the draft, as it renders on GitHub.
    A backtick run with another backtick after it on the line is a code span,
    not a fence. Lines inside an HTML comment block stay as they are, for
    strip_comments to remove.
    """
    lines, fence, indent, in_comment = [], None, 0, False
    for line in draft.splitlines():
        if in_comment:
            in_comment = "-->" not in line
            lines.append(line)
        elif fence is None:
            opener = FENCE.match(line)
            if opener and not (opener.group(1)[0] == "`" and "`" in line[opener.end():]):
                fence = opener.group(1)
                indent = len(line[:opener.start(1)].expandtabs(4))
                lines.append(CODE_MARK)
            else:
                comment = COMMENT_BLOCK.match(line)
                in_comment = bool(comment) and "-->" not in line[comment.end():]
                lines.append(line)
        else:
            closer = FENCE_CLOSE.fullmatch(line)
            if (closer and closer.group(1)[0] == fence[0] and len(closer.group(1)) >= len(fence)
                    and len(line[:closer.start(1)].expandtabs(4)) <= indent + 3):
                fence = None
    return "\n".join(lines)


def drop_details(text):
    """Return (visible text, unclosed blocks, closers with no block).

    The visible text is what a reader sees before opening any <details>.

    A collapsed block shows only its first summary, so a block nested in it,
    summary and all, is hidden with the rest. An open block shows everything.
    An unclosed collapsed block hides to the end.
    """
    kept, start, unopened = [], 0, 0
    blocks = []  # One [is_open, summary_shown] per enclosing block, outermost first.

    def shown(enclosing):
        return all(is_open for is_open, _ in enclosing)

    for part in DETAILS_PART.finditer(text):
        if shown(blocks):
            kept.append(text[start:part.start()])
        tag = part.group(0).lower()
        if tag.startswith("<details"):
            blocks.append([bool(OPEN_ATTRIBUTE.search(part.group(0))), False])
        elif tag.startswith("</details"):
            if blocks:
                blocks.pop()
            else:
                unopened += 1
        elif not blocks or (shown(blocks[:-1]) and (blocks[-1][0] or not blocks[-1][1])):
            kept.append(f" {part.group(1)} ")
            if blocks:
                blocks[-1][1] = True
        start = part.end()
    if shown(blocks):
        kept.append(text[start:])
    return "".join(kept), len(blocks), unopened


def strip_comments(text):
    """The text with HTML comments removed and markup in code spans made text.

    An unclosed comment hides to the end. A backtick run with no closing run
    of the same length before a blank line is a literal backtick.
    """
    kept, pos = [], 0
    while (start := SPAN_OR_COMMENT.search(text, pos)):
        kept.append(text[pos:start.start()])
        if start.group(0) == "<!--":
            end = text.find("-->", start.end())
            pos = len(text) if end < 0 else end + 3
            kept.append(" ")
            continue
        ticks = start.group(0)
        # After an odd run of backslashes the first backtick is escaped text,
        # and the rest of the run may still open a span.
        if len(TRAILING_BACKSLASHES.search(text, 0, start.start()).group(0)) % 2:
            kept.append("`")
            pos = start.start() + 1
            continue
        close = re.compile(rf"(?<!`){ticks}(?!`)").search(text, start.end())
        if close and not BLANK_LINE.search(text, start.end(), close.start()):
            kept.append(ticks + MARKUP_CHAR.sub("", text[start.end():close.start()]) + ticks)
            pos = close.end()
        else:
            kept.append(ticks)
            pos = start.end()
    kept.append(text[pos:])
    return "".join(kept)


def count_tables(text):
    lines = text.splitlines()
    return sum(1 for above, line in zip(lines, lines[1:])
               if "|" in above and "|" in line and TABLE_DELIMITER.fullmatch(line))


def measure(draft):
    """The draft's visible measures, and a `warnings` list of broken markup."""
    text, unclosed, unopened = drop_details(strip_comments(ESCAPED_LT.sub(r"\1", mark_fences(draft))))
    warnings = []
    if unclosed:
        warnings.append(f"{unclosed} <details> never closed")
    if unopened:
        warnings.append(f"{unopened} </details> with no <details> to close")
    pictures = len(IMAGE.findall(text)) + len(IMG_TAG.findall(text))
    tables = count_tables(text)
    code_blocks = text.count(CODE_MARK)

    text = IMAGE.sub(" ", text)
    text = LINK.sub(r"\1", text)
    text = TAG.sub(" ", text)
    text = LIST_MARKER.sub("", text)
    words = sum(1 for token in text.split() if HAS_WORD_CHAR.search(token))

    seconds = round(words * 60 / WORDS_PER_MINUTE
                    + pictures * SECONDS_PER_PICTURE
                    + tables * SECONDS_PER_TABLE
                    + code_blocks * SECONDS_PER_CODE_BLOCK)
    return {"words": words, "reading": reading_time(seconds),
            "pictures": pictures, "tables": tables, "code blocks": code_blocks,
            "warnings": warnings}


def reading_time(seconds):
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes}m {seconds}s" if minutes else f"{seconds}s"


def main(argv):
    draft = open(argv[1], encoding="utf-8").read() if len(argv) > 1 else sys.stdin.read()
    report = measure(draft)
    warnings = report.pop("warnings")
    for key, value in report.items():
        print(f"{key}: {value}")
    for warning in warnings:
        print(f"warning: {warning}")


if __name__ == "__main__":
    main(sys.argv)
