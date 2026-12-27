# Frostbolt

After installation, run Frostbolt on demand. You direct the work. A coordinator in your active conversation sends one assignment at a time to a fresh agent. There is no background process, schedule or automatic release.

## Start or stop

Use Codex's skill picker and select **Frostbolt**. The terminal and IDE use `$frostbolt`. The slash names on the diagram are labels.

| Goal | What to say |
| --- | --- |
| Try it in one chat | “Use $frostbolt here. Plan a clearer explanation of the estimate. Preserve the calculation.” |
| Use it across future chats in this checkout | “Use $frostbolt and enable it for this project.” |
| Make a decision | “Approve this proposal and the proposed checks. Delegate the build. Hold release.” |
| Investigate | “Use the saved evidence only. Diagnose the discrepancy. No fixes.” |
| Pause | “Stop Frostbolt in this chat.” |
| Remove the project default | “Use $frostbolt to turn off project mode here.” |
| Run a skill by itself | Select Altertime, Grill with Docs, TDD, Iceblock or Diagnosing Bugs directly. This leaves Frostbolt off. |

The project switch is optional. From the checkout root you can also use `frostbolt project status`, `frostbolt project on` and `frostbolt project off`. Enable only in a trusted checkout. Turning it on adds a small, removable block to its root AGENTS.md and records a matching private entry on this Mac. Keep the personal block out of team commits. Existing instructions survive removal. The block alone cannot enable a copy. A Git checkout is scoped to its worktree. For ordinary folders start at the same folder each time. Open a fresh chat after changing the project default so Codex reads current instructions. A chat opt-out takes priority.

## Continue in another chat

Say “Prepare a fresh chat for the next step.” When no worker is active and the evidence still matches, copy the **Continue in another chat** prompt. Open a fresh chat in the same checkout, edit the request if needed and send it. Until you do that, you can keep working here. A prompt becomes stale if the original task advances.

For example, a completed build can move to independent QA. If QA has already finished, the new coordinator shows the outstanding decision without rerunning the tests. A prompt cannot authorize edits, fixes, installation or release. If an agent was interrupted, confirm its state before moving. See [manual continuation](../skills/frostbolt/references/continuation.md).

The coordinator waits for meaningful events during a worker assignment. It can record optional token deltas already provided by the host. Missing measurements stay unknown. Frostbolt can advise when to move, but it cannot control Codex wakeups or suppress required status calls.

## Rehearse the decision

Run `frostbolt demo` after setup to see two tests pass while an independent CSV example fails. Exit code 1 is intentional. Run `frostbolt demo --repair` to repeat the failure and let the exercise make and check one fix. These simulated turns use disposable local files and real Iceblock evidence. They do not run models, open the current checkout or create a real approval.

## What happens next

The coordinator checks whether the brief is current. Altertime recovers missing context. If a choice changes the design, the researcher uses Grill with Docs. A separate reviewer challenges the plan. You approve, revise or stop. For an approved testable change the builder uses TDD. A fresh reviewer uses Iceblock on the exact result. A diagnosis, repair or additional run requires your decision. A repair covers one correction and one independent retest. If no approved feature exists, native tests and the open verification gap are reported separately.

## What the helper records

The 0.6 helper stores one task with numbered revisions, independent evidence and a single-use decision at each gate. The owner can build directly. Role briefs use only the active scope and verified factual references. New instructions replace only explicitly named fields. Local approvals do not authorize installation or release.

The source inventory includes Git HEAD and index, pre-existing edits, ignored and untracked working files. External packages use a separate closed inventory. Inputs, reviewed procedures, expectations and protected paths are reopened at decision boundaries. Keep scratch and logs outside those roots. Streaming hashes cover file contents. Links, nested repositories, unsupported objects and incomplete reads require a narrower review boundary.

A current assessment separates native facts, per-claim Iceblock outcomes, completeness, standards and infrastructure. A changed package, procedure or receipt blocks reliance on that assessment even after a restart. Restoring the same bytes cannot erase the incident. An unchanged disclosed gap can be accepted with its risks. Acceptance preserves the finding.

The helper never authenticates a person or observes every host action. Worker IDs and owner direction must come from the actual host and conversation. For external work a reviewer must independently reproduce execution on isolated pinned copies. A missing runtime observation remains open. Neither an assertion in a report nor a source-only review establishes package behavior.

## Using the 0.6 CLI

See [coordinator commands](../skills/frostbolt/references/dispatch.md) and [JSON records](../skills/frostbolt/references/records.md). Read-only entry points include `project status`, `brief`, `recover`, `status ID`, `history ID`, `handoff ID` and `evidence ID`. Ordinary writes need the private writer object via standard input. Keep credentials in secure coordinator state, never in logs, prompts or handoffs.

Reserve before launch. Attach the actual worker ID and preserve the global slot on uncertain acknowledgement or interruption. On explicit owner handoff, the successor in the original checkout compares the prior generation, obtains a new private writer and reconciles any existing assignment. A late result can be saved without advancing the phase. A QA-only resume grants no editing rights. A move requires new design review and owner approval before edits.

## Data separation and rollback

Version 0.6 creates `supervised-v6.sqlite3` only in the selected kit. A neighboring 0.5 `projects.sqlite3` is read-only history. Unresolved old workers block new writes. Legacy commands cannot grant authority. There is no in-place migration or automatic cross-kit coordination.

Use only a separate disposable home to rehearse. Keep the prior kit, database, events, evidence and applicable sidecars read-only. Reconcile all occupied slots before changing kits. The installer refuses occupied destinations. To roll back, stop using the trial kit after reconciliation, preserve its evidence separately and return to a clean prior-version environment with no active approvals. Never restore an old writable approvals database, switch live paths automatically or run two coordinators over the same work.

## Maintenance

The six guides live in `~/.codex/skills/`. For new installs, `~/.agents/skills/` links to those same guides. Their `agents/openai.yaml` files each specify `allow_implicit_invocation: false`. The coordinator selects the exact local guide for an active assignment. No changes to global hooks, general instructions or model defaults are required. Iceblock keeps its own profiles and evidence under `~/.codex/iceblock/`. Only a matching scope applies. The full workflow for a reviewer is in [Iceblock's guide](../iceblock/WORKFLOW.md).

Run these tests in disposable directories with the installed helper and matching Iceblock kit available.

```sh
python3 -IB ~/.codex/frostbolt/tests/test_workflow.py
python3 -IB ~/.codex/frostbolt/tests/test_supervision.py
python3 -IB ~/.codex/frostbolt/tests/test_boundaries.py
python3 -IB ~/.codex/frostbolt/tests/test_continuity.py
python3 -IB ~/.codex/frostbolt/tests/test_controls.py
python3 -IB ~/.codex/frostbolt/tests/test_iceblock.py
```

The three companion guides are locally written adaptations of [Matt Pocock's engineering skills](https://github.com/mattpocock/skills/tree/main/skills/engineering). The question and diagnosis stages are read-only. No separate dependency skills are installed.
