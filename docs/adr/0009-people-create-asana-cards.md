# People Create Asana Cards

Agents never create Asana cards; only people do. Agents may update an existing card, such as adding a GitHub issue to its Progress list, but they still leave its status, section, and assignee alone unless asked. We chose this because a new card starts other workflows on a shared board the client reads, and an agent that creates bogus cards would confuse the whole team.

## Consequences & Tradeoffs

`to-spec` and `to-tickets` used to publish to Asana. They now publish GitHub issues, which fits the earlier split where Asana holds the work the client should see and GitHub issues hold everything else. When a spec serves an existing card, `to-spec` links the card from the issue and adds the issue to the card's Progress list. When work needs a card that does not exist yet, a person makes it. The global `CLAUDE.md` Asana section says so and no longer names a section for new cards.

We rejected having `to-spec` create a card when the user says the client should see the work. The cost of the rule is a small manual step, and it guards against the failure that matters: cards on a client-facing board that nobody meant to promise. The change is #122.
