# Reviewing one feature with Iceblock

Use the general skill for the procedure. Keep the rule, example inputs, external standard and test command with their exact checkout and feature. The shared skill does not need project examples, previous handoffs or benchmark answers.

## A normal review

Run this from a trusted checkout. Replace the feature with one returned by the first command.

```sh
iceblock scope "$PWD"
feature=order-export
iceblock scope "$PWD" --feature "$feature"
iceblock review "$PWD" --feature "$feature"
```

1. Read the feature's requirement, domain, authority and exclusions. Use `scope … --guide` only for the matching, approved guide. A copied folder, project note or earlier green result grants no authority.
2. Inspect the change against an independent specification and the existing tests. Start with one failing public example. Keep the original expectation while investigating. Exercise alternative implementations, boundary inputs and state transitions.
3. Wait for `review` to finish. It resolves an approved native command, captures native results, runs the good and faulty controls twice, runs the subject twice and validates the linked receipts. The agent can investigate further. It cannot set the command's result.
4. Report the exact feature, revision, examples and native counts, uncovered cases and the receipt. An exit code of 0 applies only to that invocation. Local QA grants no release authority.

For a fresh project without a match, inspect the project's own instructions and run relevant trusted tests in disposable state. Explain the coverage gap. Do not borrow a similar feature's profile. `verify-kit check` remains available for a single reviewed finite contract. Specialized solver and proof commands keep their own evidence and assumptions.

## Evidence levels

* The default text has the outcome, revision prefix, counts, replay, first small contradiction, run ID and seal.
* `--json` adds the project fingerprint, audit location, native signal, scope and a bounded witness. `truncated` names omitted details. For large inputs use full evidence.
* `--full` returns the checked parent record, both native streams and the linked checker record. It can contain sensitive test values. Browser screenshots remain on disk in the checker's receipt directory. A structured native report and a verifier computation are separate evidence sources.

Use the run ID and seal printed by the same review. This command reopens the evidence without rerunning the program.

```sh
iceblock evidence "$PWD" --feature "$feature" --run "$RUN" --seal "$SEAL" --json
iceblock evidence "$PWD" --feature "$feature" --run "$RUN" --seal "$SEAL" --full
```

A stale record is history. Check `current` before interpreting the nested historical status. A seal detects accidental corruption against a separately retained digest. A local user with write access can replace code or files. Reviewer names and hashes do not authenticate a person. A fresh review remains necessary for changed behavior.

## Read the result

| Decision | Meaning | Exit |
|---|---|---|
| TESTED | All required finite examples agreed, controls discriminated, replay was stable and the native floor was met. | 0 |
| VIOLATION | A reviewed input disagreed in two executions. Investigate the specification and adapter as well as the target. | 1 |
| INCONCLUSIVE | The signal is unreliable. Look at the identity, environment, test coverage, control or replay. | 2 |
| UNTESTED | Requested coverage is absent. Native-only success leaves the independent claim open. | 2 |
| VERIFIED | Reserved for a separate proof within stated assumptions. This finite review cannot issue it. | Separate proof runner |

`complete` is a second axis. A reproduced contradiction stays visible when native tests fail, with `complete=false`. A native failure alone can have many causes and cannot establish a specific defect in the selected claim. Skips within an explicitly reviewed allowance remain visible. Investigate their reasons before relying on that coverage. An interrupted run with no saved decision cannot support a pass.

## Register a native procedure

An independent reviewer first checks the feature's rule and examples using the [profile workflow](README.md#add-a-project-without-adding-files-to-its-checkout). To bind the native tests, create a private draft.

```sh
iceblock draft "$PWD" --feature "$feature"
```

Edit only the returned `native.json`. This sample expects a trusted Python script with a unittest summary. Adapt the counts and file patterns to the actual suite.

```json
{
  "version": 1,
  "runner": "python",
  "entry": "tests/run_checks.py",
  "args": [],
  "format": "unittest",
  "min_total": 12,
  "min_passed": 12,
  "max_skipped": 0,
  "timeout": 60,
  "protected": ["test_config.json"],
  "test_globs": ["tests/test*.py"],
  "env": {"APP_TEST_HOME": "{scratch}"}
}
```

* Choose `python` for the kit's isolated Python with `-IB`, `node` for Node or `program` for an executable in the target checkout. The working directory is the checkout. The entry is an exact, nonlinked relative path. Use a list of literal arguments. Keep secrets and shell command text out of the plan.
* `unittest` requires a single final count and OK summary. `counts` requires only a JSON object with integer `passed`, `failed` and `skipped` fields on stdout, empty stderr and zero failures. Both require a zero process exit, a positive passing floor, enough total tests and no excess skips. Use a reviewed adapter to translate a different runner's real results. An unrecognized format stays inconclusive.
* `protected` binds additional fixed files. `test_globs` binds matching files in specified directories, using `*` in the filename only. Include every relevant test directory. A new or removed match changes the fingerprint. These lists do not automatically discover every transitive dependency.
* Environment values may use `{scratch}`. The launcher uses disposable home, cache and temporary directories. Run only trusted code. The coordinator has no authority over arbitrary commands invoked outside this workflow.

```sh
iceblock inspect "$PWD" --feature "$feature"
```

Review the absolute root, command, environment, thresholds, dependency hashes, verifier and approved feature digest with an independent reviewer. Only after actual review, supply their name and the exact reviewed fingerprint. Never automatically pipe the result of inspection into approval.

```sh
iceblock pin "$PWD" --feature "$feature" --fingerprint "$REVIEWED_SHA256" --reviewer "$REVIEWER"
iceblock review "$PWD" --feature "$feature"
```

Changed procedures require a higher version and a separate review. A procedure without an approved feature may run native tests alone. It returns UNTESTED for the independent claim. Adding the feature later changes the binding and requires review.

## Isolate state

The revision combines the exact canonical project, feature, declared source and procedure inputs, and Git HEAD where present. Approval binds the tested command and dependencies. `tracked` source policies let changed candidate bytes be tested with a new identity. `reviewed` source policies require explicit reapproval on change.

A checkout lock prevents two coordinated reviews from sharing the same target at once. A local metadata check compares the tree around the native phase and individual checker attempts. On Git projects this includes tracked and nonignored untracked files and top-level files. Nested ignored state, transient writes, devices and services can escape observation. On non-Git trees the check visits up to 250,000 entries. Neither the metadata check nor temporary directories provide a security sandbox.

When the checkout changes mid-run, stop and inspect the diff, new files and concurrent work. Iceblock retains the evidence and leaves the checkout alone. Use clean disposable state. The next review stays blocked until the monitored state is restored or the affected native procedure receives a newly reviewed version. Never erase another person's changes or approve an expectation to make a failing run pass. If the application and adapter disagree, exercise the public interface independently before blaming the software.

## Measure quality

```sh
iceblock metrics "$PWD" --feature "$feature"
iceblock bench
iceblock metrics --run "$BENCH_RUN" --seal "$BENCH_SEAL"
```

Use the benchmark run ID and seal from `iceblock bench`. Add `--json` to inspect both conditions and the exact counts. The [frozen design](benchmarks/quality/Protocol.md) includes 18 distinct cases in 36 paired executions. A passing regression means the suite recognized the expected outcomes, including deliberate failures and abstentions. The deterministic suite makes zero model calls. History of an ordinary project has no independent ground truth. Unknown rates and agent costs remain null.

### Score another study

Keep expected labels and measured replies in separate files. Freeze the digest of the labels before running the trial. Give the candidate only the task and its allowed inputs. Use a separate ledger per model, tokenizer and condition.

```json
{"format":"iceblock-labels/1","cases":[{"id":"c1","outcome":"VIOLATION","witness":{"id":"boundary","observed":8}}]}
```

```json
{"format":"iceblock-observations/1","model":"example","tokenizer":"v1","rows":[{"id":"c1","outcome":"VIOLATION","witness":{"id":"boundary","observed":8},"evidence":true,"complete":true,"input_tokens":212,"output_tokens":28}]}
```

```sh
iceblock metrics --labels labels.json --sha256 "$FROZEN_SHA256" --trials measured.json --json
```

The harness determines evidence and completion independently. The model supplies only its answer. These ledgers are self-reported study inputs and cannot generate a trusted project verdict. Record both usage counts as null when unavailable. Missing trials count toward incomplete work and invalidate a total token estimate. Duplicate or unexpected IDs, changed labels and malformed usage are rejected.

| Measure | Counted when |
|---|---|
| False pass | A model reports a pass on a labeled defect or gap. |
| Unsupported pass | A pass lacks the required evidence, completion, exact label or witness. |
| False alarm | A violation is reported on a healthy or unresolved case. |
| Missed defect | A known defect received no violation verdict. A violation with an unusable witness is counted separately as unsubstantiated. |
| Incomplete | Required evidence or completion is missing, or the outcome is unresolved. |
| Correct decision | The expected verdict and witness match and the requested evidence was collected. Correct abstention earns credit here. |
| Successful verification | A correct, complete and resolved decision. This includes fully established failures. |
| Tokens per success | All measured input and output tokens across attempts divided by successful verifications. The cost is unknown without complete usage or a nonzero denominator. |

A run can appear in multiple counters. In particular a false pass on a real defect also counts as a miss. Compare matched cases and conditions. Do not pool different tokenizers.
