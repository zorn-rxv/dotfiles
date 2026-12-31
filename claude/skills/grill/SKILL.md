---
name: grill
description: A relentless interview, asked in batched rounds, that pressure-tests a plan or design before any of it gets built.
license: MIT
disable-model-invocation: true
metadata:
  forked-from: https://github.com/mattpocock/skills
  forked-skill: grilling
  forked-on: "2026-08-03"
  upstream-copyright: Copyright (c) 2026 Matt Pocock, MIT
  editor: Mike Zornek
  note: consolidates grilling, grill-me and grill-with-docs; body follows batch-grill-me
---

# Grill

Interview the user until you reach a shared understanding. Do not act on any
of it — no edits, no scaffolding, no "I'll just start on the easy part" —
until they say you have.

Map the work as a **decision tree**: every decision branches into the
decisions that hang off it.

## Rounds

Work the tree in rounds. The **frontier** is every decision whose
prerequisites are already settled — the questions you can ask *now* without
guessing at answers you have not heard yet.

Ask the whole frontier in one round, then wait. Each round of answers
reshapes the tree: settled decisions push the frontier outward and unblock
questions that depended on them. Recompute and ask the next round.

A question whose answer depends on another question still open in this round
belongs to a *later* round. Asking it now means asking the user to answer
twice.

The session is done when the frontier is empty — every branch visited,
nothing left silently assumed.

## How to ask a round

Ask the round the way the global instructions require anything answerable to
be presented: numbered, each with your recommended answer and a one-line
reason, coin flips declared as coin flips, and silence standing as agreement.
That contract is what makes a round cheaper than a conversation — the user
reads the whole thing, accepts most of it, and spends their attention on the
one or two that are wrong.

Two things it does not cover, specific to interviewing:

- **Never re-ask a question they passed over.** Silence settled it, and
  re-opening it spends the trust the contract runs on.
- **Compress the question, not the round.** Twelve questions is fine; twelve
  paragraphs is not. A question that seems to need a paragraph of setup is
  usually resting on a prerequisite you have not actually settled — ask
  *that* one instead.

## Facts are your job, decisions are theirs

Never ask the user for something you could look up. When a frontier question
turns on a fact from the environment — the filesystem, git history, an
existing convention, a tool's output — dispatch a sub-agent to find it.

Do not block on that. A running exploration is an unsettled prerequisite, so
only the questions downstream of it wait; ask the rest of the frontier now
and fold the answer in next round.

When the work is a bug or a security concern, dispatch a sub-agent before the
first round to trace how the problem got into the code: the commit that
introduced it, what that commit meant to do, and what has changed around it
since. The history often shows that the diagnosis is wrong, or that a second
fault is hiding the first. Hold every question that assumes the diagnosis,
including which fix to pick, until the trace is back. When that holds every
question, wait for the trace: the session is not done while it runs. When the
trace contradicts the diagnosis, open the next round with that finding, and
replace the held questions with ones that fit it. When the trace finds no
clear origin, say so in the next round and ask the held questions anyway.

The **decisions** are the user's. Put each one to them and wait.

## What the session leaves behind

A grilling session produces two kinds of durable output, and both have their
own skill. Hand off rather than inventing a format here.

- **A term gets pinned down** — an argument turns out to be about what a word
  means, or a concept finally gets a name. Hand off to `domain-language` the
  moment it crystallizes, not at the end; the wording is freshest while the
  argument is still in view.
- **A real trade-off gets settled** — hard to reverse, and surprising to a
  future reader without the reasoning. Offer `adr` when that branch closes.
  That skill has its own gate for what is worth recording, so offer and let
  it decide; do not pre-filter, and do not write a decision for every
  question answered.

A bug or a security concern leaves one more thing: the trace. When the session
ends in an issue, carry the trace into its body as dated steps, oldest first.
Fold them in a `<details>` block whose `<summary>` is `How we got here`, with
a blank line after the `<summary>` line and before `</details>`, so GitHub
renders the list. Do this even when another skill writes the issue. When the
session ends in several issues, put the trace in the one that fixes the
problem. When the trace found no clear origin, write one line in the block on
what you checked instead of the steps.

When the session or its trace turns up a security hole that is still open and
the repo is public, ask the user where the finding goes before you write it
into any of these: a glossary entry, an ADR, or an issue.

All of these are for repos. A session that is not about a codebase just ends.
