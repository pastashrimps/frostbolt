---
name: tdd
description: Implement a specific authorized behavior test-first. Use by explicit request or an approved Frostbolt build or repair assignment.
---

# /tdd

Use only for a direct request or an explicit Frostbolt build or repair assignment. A discussion or request for a plan gives no edit permission. Do not delegate or open unrelated skill guides.

1. Match the approved starting version, existing edits and public contract. Check the applicable project instructions. Capture the relevant baseline in disposable state. Preserve user changes, independent expectations, test thresholds and verification procedures. Report drift or a baseline that makes the requested comparison unreliable.
2. Pick a single behavior that the user can observe. Write the smallest focused regression example through a public interface. Run it against the starting version. Establish that it fails for the intended reason. A broken environment or import error cannot serve as that failure. If it already passes, verify the baseline and report the discrepancy before expanding scope.
3. Make the smallest in-scope change that passes. Rerun that example and affected checks. Repeat one behavior at a time. Preserve coverage for previously passing behavior. Avoid speculative refactors and tests coupled to private implementation details.
4. A repair is limited to the approved failure and reviewed regression case. New expectations, broader fixes and changed verifiers require a new decision. Stop if the assigned evidence cannot be collected reliably.
5. Return starting revision, changed paths, failing and passing observations, exact checks, skips, limitations and evidence links. Separate the file list and evidence locations from your assessment. Leave the independent verdict and release decision open.

Local adaptation of Matt Pocock’s [test-driven development practice](https://github.com/mattpocock/skills/tree/main/skills/engineering/tdd).

## Supervised 0.6 work

Use only the current revision, named package and exact paths. Respect protected roots and isolate logs and profiles in the declared scratch area. Ask the coordinator to record each checkpoint against the public assignment ID. Keep writer credentials, tickets and gates with the coordinator.

For each behavior preserve the expectation, both controls, approved procedure, actual invocation, resolved executable or loaded artifact, dependencies, inputs, working directory, observed result and limits. Use an isolated pinned copy and demonstrate equivalence. An unidentifiable runtime stays open. An import error does not count as a behavioral failure. Only a documented alternative already challenged by reviewer A and approved by the owner can cover an untestable or already-passing baseline.

After one behavior passes, start the next approved baseline there. Revalidate earlier passing checks on the final changed candidate. Preserve all observations. A reviewed repair witness supplies the failing example even when a smoke test already passes. Keep that control and require a fresh independent retest.

Return an exact change inventory, reason per path and evidence links. Keep failures, optional skips with reasons and pre-existing warnings visible. Escalate changed procedures, assertions, inputs, exceptions and broader fixes to design review. Do not retry a failed check, fix unrelated code or grant approval. One explicitly scoped repair ends after one correction for a fresh reviewer.
