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

## Rehearse the decision

Run `frostbolt demo` after setup to see two tests pass while an independent CSV example fails. Exit code 1 is intentional. Run `frostbolt demo --repair` to repeat the failure and let the exercise make and check one fix. These simulated turns use disposable local files and real Iceblock evidence. They do not run models, open the current checkout or create a real approval.

## What happens next

The coordinator checks whether the brief is current. Altertime recovers missing context. If a choice changes the design, the researcher uses Grill with Docs. A separate reviewer challenges the plan. You approve, revise or stop. For an approved testable change the builder uses TDD. A fresh reviewer uses Iceblock on the exact result. A diagnosis, repair or additional run requires your decision. A repair covers one correction and one independent retest. If no approved feature exists, native tests and the open verification gap are reported separately.

## What the helper can enforce

`~/.codex/frostbolt/bin/frostbolt` stores compact, project-scoped records in private `projects.sqlite3`. The state machine checks sequence, distinct worker IDs, one open worker, current decision IDs, checkout fingerprints and Iceblock evidence. It never calls a model, runs arbitrary project commands or grants release rights. Codex performs reasoning and delegation. User approval is recorded by the coordinator, not independently authenticated. The helper cannot control actions outside the workflow or guarantee that an agent follows directions. Keep test logs and credentials out of notes.

The fingerprint checks Git HEAD, index entries, working file bytes and nonignored new files. It excludes ignored state, external services and live dependencies. For ordinary folders it reads the local tree. Large trees, special files and submodules may require a narrower boundary. Read failures block progress. Select the actual project before starting. Never carry a decision from one checkout to another.

If a task is interrupted, ask the coordinator to recover the open assignment in the original checkout. `frostbolt recover` returns its ID and ticket. Verify the worker has stopped before canceling. Use `frostbolt history ID` for recent findings. Recovery does not approve anything.

## Maintenance

The six guides live in `~/.codex/skills/`. For new installs, `~/.agents/skills/` links to those same guides. Their `agents/openai.yaml` files each specify `allow_implicit_invocation: false`. The coordinator selects the exact local guide for an active assignment. No changes to global hooks, general instructions or model defaults are required. Iceblock keeps its own profiles and evidence under `~/.codex/iceblock/`. Only a matching scope applies. The full workflow for a reviewer is in [Iceblock's guide](../iceblock/WORKFLOW.md).

Run these tests in disposable directories with the installed helper and matching Iceblock kit available.

```sh
python3 -IB ~/.codex/frostbolt/tests/test_workflow.py
python3 -IB ~/.codex/frostbolt/tests/test_iceblock.py
```

The three companion guides are locally written adaptations of [Matt Pocock's engineering skills](https://github.com/mattpocock/skills/tree/main/skills/engineering). The question and diagnosis stages are read-only. No separate dependency skills are installed.
