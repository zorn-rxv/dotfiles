---
name: to-spec
description: Turn the current conversation into a spec and publish it as a GitHub issue — synthesis of what you have already discussed, not a fresh interview.
disable-model-invocation: true
license: MIT
metadata:
  forked-from: https://github.com/mattpocock/skills
  forked-skill: to-spec
  forked-on: "2026-08-03"
  upstream-copyright: Copyright (c) 2026 Matt Pocock, MIT
  editor: Mike Zornek
---

Takes the current conversation and codebase understanding and produces a spec (you may know this document as a PRD).

**Synthesize, do not interview.** Work only from what has already been settled. If the decisions are not settled yet, say so and stop — `/grill` is the tool for settling them.

Specs live in GitHub issues, in the repo you are in. Never create an Asana card: only people create them, as the global Asana rule says. The spec serves an Asana card when the user passes the card's URL, or when the conversation names the card it delivers. Then the issue links the card, and the card's Progress list links back.

## Process

1. Explore the repo to understand the current state of the codebase, if you haven't already. Use the project's domain glossary vocabulary throughout the spec, if it has a glossary, and respect any ADRs in the area you're touching.

2. Sketch out the seams at which you're going to test the feature. Existing seams should be preferred to new ones. Use the highest seam the project already has — `tdd`'s reference notes give the ladder. If new seams are needed, propose them at the highest point you can. The fewer seams across the codebase, the better - the ideal number is one.

Check with the user that these seams match their expectations.

3. Write the issue body using the template below, and save it to a file. Its visible part is the Problem and Solution, written for a teammate who reads nothing else. Write both in full, and let `scannable` move their depth into `<details>` in step 4. The full spec goes below them, inside a `<details>` block whose `<summary>` line is `Full spec`, so it can run as long as it needs to. When the spec serves an Asana card, the body's first line is `Asana card: <URL>`, alone.

4. Hand the file to `scannable` as an issue body. It fits the Problem and Solution to the issue-body budget and leaves the full spec alone, because text inside `<details>` does not count. Read its list of what it moved and cut, and restore anything it got wrong.

5. Show the user the issue's title and the edited body, and publish only on their go-ahead, because the issue is shared with the team. When they edit the file before they approve, hand it to `scannable` again, and show them what it changed. The issue must say only what they approved. When the spec serves an Asana card, first read the card with `get_task` and `opt_fields: html_notes`, because `get_task` leaves that field out by default and plain `notes` cannot show whether a Progress list exists. Then also show the line you will add to its Progress list. When the card has no Progress list, say so, and show the heading and list you will add.

6. Publish it from the file, rather than an inline `--body`, which loses backticks in fish, silently:

   ```
   gh issue create --title "<title>" --body-file <path>
   ```

   When `scannable` reported an overage, end the command with a line `# overage: <the reason it gave>`. The budget hook then asks the user to approve the post. Without the line, the hook stops it.

7. When the spec serves an Asana card, add the new issue to the card's Progress list. Read the card again the same way just before the write, because someone may have edited it since step 5. Add one list item that links the issue, or, when the card has no Progress list, the heading and list you showed in step 5, at the top of its body. Escape `&`, `<`, and `>` in the item's text, because `html_notes` is XML. Write `html_notes` back with `update_tasks`. Change nothing else on the card, and nothing else in its markup, even markup that looks malformed. When `update_tasks` fails, you may correct only the markup you inserted. When it still fails, stop and tell the user, because editing the rest of the body silently changes what the client reads.

8. Give the user the new issue's URL.

<spec-template>

## Problem

The problem that the user is facing, from the user's perspective.

## Solution

The solution to the problem, from the user's perspective.

<details>
<summary>Full spec</summary>

## User Stories

A LONG, numbered list of user stories. Each user story should be in the format of:

1. As an <actor>, I want a <feature>, so that <benefit>

<user-story-example>
1. As a mobile bank customer, I want to see balance on my accounts, so that I can make better informed decisions about my spending
</user-story-example>

This list of user stories should be extremely extensive and cover all aspects of the feature.

## Implementation Decisions

A list of implementation decisions that were made. This can include:

- The modules that will be built/modified
- The interfaces of those modules that will be modified
- Technical clarifications from the developer
- Architectural decisions
- Schema changes
- API contracts
- Specific interactions

Do NOT include specific file paths or code snippets — they go stale fast. The one exception is a snippet that came out of a prototype and pins a decision down; `prototype`'s capture rules say how to carry one across.

## Testing Decisions

A list of testing decisions that were made. Include:

- A description of what makes a good test (only test external behavior, not implementation details)
- Which modules will be tested
- Prior art for the tests (i.e. similar types of tests in the codebase)

## Out of Scope

A description of the things that are out of scope for this spec.

## Further Notes

Any further notes about the feature.

</details>

</spec-template>

GitHub renders Markdown inside `<details>` only with a blank line after the `<summary>` line and before `</details>`, so keep both.
