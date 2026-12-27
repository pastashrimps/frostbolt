# How to verify this copy

On a trusted machine run `python3 -IB install.py --check` from the source folder. Compare the manifest with an independently trusted copy if available. It covers the listed files only. Manually inspect additional files and any change before distribution.

## Verify the 0.6.0 download

Before extracting the ZIP, open the [release page](https://github.com/pastashrimps/frostbolt/releases/tag/v0.6.0) and find the checksum for `frostbolt-0.6.0.zip`. From the folder containing that file, run the following command.

```sh
shasum -a 256 frostbolt-0.6.0.zip
```

Compare all 64 hexadecimal characters with the value shown on the release page. Stop on a mismatch. An archive checksum checks the downloaded bytes. The source manifest checks the files inside the archive. Neither authenticates the publisher on its own.

## Check this revision

From the repository root, run `python3 -IB scripts/check.py`. It installs into a temporary home and exercises both demo paths, activation and evidence handling. This is an offline test. Use the [getting started guide](GETTING_STARTED.md) to also confirm package downloads and skill discovery on the target Mac.

## What the 0.6 checks establish

The offline suite exercises stale prompts, interrupted workers, recovery, changed files, independent review and read-only 0.5 history. It includes ten synthetic defect and control pairs plus a valid alternative. The host simulation checks how repeated failures are reported while waiting for a worker.

A smaller status message measures fewer bytes. To compare token use, run the same task with equivalent evidence and decisions, and report actual counters separately from estimates. Missing measurements stay unknown. The offline suite cannot establish token savings, live agent behavior or host reliability.

## Repeat the checks

Run against a disposable or fresh installation described in [setup](../iceblock/SETUP.md). Use a trusted kit, Git, Python, a compatible Z3 Python binding for the adapter and Node for the paired regression. The tests create disposable synthetic projects. Their simulated approvals apply only in those projects.

```sh
export PATH="$HOME/.local/bin:$PATH"
cd "$HOME/.codex"
python3 -IB frostbolt/tests/test_workflow.py
python3 -IB frostbolt/tests/test_supervision.py
python3 -IB frostbolt/tests/test_boundaries.py
python3 -IB frostbolt/tests/test_continuity.py
python3 -IB frostbolt/tests/test_controls.py
python3 -IB frostbolt/tests/test_iceblock.py
cd iceblock
python3 -B -m unittest discover -s checks
python3 -IB examples/dispatch/test_dispatch.py
python3 -IB adapters/xcode/test_adapter.py
verify-kit adapter
verify-kit python examples/packing.py
iceblock bench
```

The final command writes private results. Set the two shell variables below to the run identifier and seal printed by the same run. The metrics command audits the saved result.

```sh
RUN='replace-with-the-run-id'
SEAL='replace-with-the-matching-seal'
iceblock metrics --run "$RUN" --seal "$SEAL"
```

## Historical baseline before the discovery links and CLI demo

A fresh test home on Apple Silicon used Python 3.15.2, Hypothesis 6.177.1, sortedcontainers 2.4.0, the z3-solver 5.5.0.0 Python distribution and the host’s Node 24.24.0 and Git 2.56.1. Only the test home received the new environment. No personal project registrations or live approvals were available.

| Check | Observed | What it exercises |
| --- | --- | --- |
| Coordinator | 14 passed | Assignment order, opt-in, cancellation, drift and owner decisions |
| Frostbolt and Iceblock together | 8 passed | Real fixture receipts, isolation, stale inputs, failed controls, repair and retest |
| Iceblock engine, workflow and metrics | 45 passed | Identity, typed comparisons, coverage, procedure and reporting failures |
| Dispatch exercise | 3 passed | Delivery counts on synthetic batches |
| Optional bounded adapter | 12 controls passed | Supported translation, agreement, gaps, unreachable inputs and unknown answers |
| Packing exercise | Bounded claim verified | 0–40 parcels, rates 2–9 and the specified arithmetic only |
| Paired benchmark | 36 correct decisions in 18 pairs | Four code examples tested in clean and misleading contexts |
| Install conflict | All 11 existing destinations rejected | The three launcher contents stayed unchanged |

The 36 decisions included **20 resolved and complete** and **16 incomplete**. The suite intentionally contains absent or unreliable evidence. Preserving a gap is the correct outcome on those cases. No false passes, false alarms, missed known defects, unsupported detections, paired differences or surfaced marker strings were observed. These trials make no model calls. They do not estimate performance on unfamiliar projects, prove a live agent followed instructions or measure billed token use.

The [Apple exercise](XCODE.md) used an isolated copy of Iceblock. Nineteen adapter tests passed without launching Xcode. Seven macOS integration runs covered a package, a project, a workspace and three package variants with independent replay. No user project or approval from those runs is included. Simulator behavior has synthetic coverage only.

If the verifier, fixtures, labels or protocols change, rerun the relevant checks. Preserve failures, inspect the difference and obtain independent review before updating any pin. Keep benchmark artifacts outside the source repository.
