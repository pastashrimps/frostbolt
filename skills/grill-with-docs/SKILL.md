---
name: grill-with-docs
description: Clarify a design choice that changes observable behavior, using the project's terminology. Run by explicit request or Frostbolt planning assignment.
---

# /grill-with-docs

Start only on a direct request or an explicit Frostbolt planning assignment. Work read-only. Do not start another skill or a worker.

1. State the goal in the project's language. Check only the relevant glossary, public interface, decisions, examples and code. Resolve factual questions from those sources and cite the decisive location. Separate product decisions from implementation details.
2. Compare the plausible meanings on the same example. Ask the single question whose answer most changes the design. Include a recommended answer, the strongest alternative and the observable difference. If delegated, return that question to the coordinator, then stop. Never invent an owner answer.
3. Apply the answer to the open decisions. Repeat only for remaining material choices. If two terms conflict, propose one definition and a counterexample. Record unresolved decisions clearly.
4. Once clear, recommend a scoped plan. Include the observable behavior, independent requirement, how a wrong implementation would fail, public tests, exclusions, trade-off, evidence sources and outstanding risks. Leave documentation edits, approval, implementation and independent review to their authorized stages.

Locally adapted from Matt Pocock’s [grill-with-docs](https://github.com/mattpocock/skills/tree/main/skills/engineering/grill-with-docs). This edition combines the questions and terminology work in one read-only guide.

## Revision discipline

Work from the current objective and factual references only. Check the relevant decisions already made before asking. State which approved constraint a proposed change would replace. Preserve other restrictions, especially offline operation, protected data and output locations. If destinations conflict or a permission is ambiguous, stop the affected action and present one decision. A past answer never authorizes a build.

For a supervised proposal, distinguish positive examples, negative controls, the independent expectation and existing verification procedures for each claim. Include the smallest applicable standards checks, pre-existing local edits, planned changes, evidence locations, exclusions and a reviewed alternative for any TDD exception. Record what would distinguish a correct implementation from a plausible shortcut.
