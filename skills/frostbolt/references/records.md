# 0.6 records

The coordinator translates the owner's decisions into these records. Show material differences in ordinary language. Store JSON documents outside the checkout. A file supplies data only. Private task writes require the current coordinator credential on stdin.

All examples are illustrative. Substitute exact canonical absolute paths. Use separate, narrow, existing directories for source and scratch. No links, special files or traversal. Relative change lists use `source/` or `package/`. A single external file or the destination directory itself is `package`. List new and removed directories as well as files. Keep generated logs and profiles in scratch. Plan, procedure, expectation and proposal files must remain outside scratch and writable targets.

## Scope and revision

```json
{
  "package": null,
  "scratch": "/private/tmp/trial/logs",
  "changes": ["source/value.txt"],
  "protected": ["/private/tmp/trial/app/contract.txt"],
  "inputs": [],
  "constraints": ["Offline"],
  "forbidden": ["No uploads", "No installation"],
  "policy": "Keep checks and independent review evidence with this trial.",
  "exceptions": []
}
```

A direct QA request ordinarily uses an empty change list and names the existing subject. An external package can be a file or a directory. Its root must be separate from source, scratch, inputs and protected paths. A new build destination may be absent initially if its parent exists. Source-only checks leave an external package open. Use explicit files for large inputs and protected model references. File contents are streamed for hashing. A failed scan blocks the transition.

A revision supplies one new goal and the exact fields explicitly replaced. Other restrictions survive. Resolve ambiguous replacements before applying them. The coordinator must never treat a new destination as a waiver of offline or protection rules.

```json
{"goal":"Stage only in a private sibling","replace":{"package":"/private/tmp/trial/isolated"}}
```

## Proposal

```json
{
  "plan": "/private/tmp/trial/review/plan.md",
  "claims": [{
    "id": "public-value",
    "behavior": "Expose the revised public value.",
    "positive": "The new value matches the independent contract.",
    "negative": "The previous value differs.",
    "expectation": "/private/tmp/trial/review/expected.txt",
    "feature": null,
    "alternative": null
  }],
  "checks": [{
    "id": "compare",
    "claim": "public-value",
    "category": "behavior",
    "required": true,
    "method": "bytes",
    "procedure": "/private/tmp/trial/review/check.md",
    "target": "source/value.txt",
    "dependencies": []
  }],
  "new_tests": {}
}
```

Use unique lower-case IDs with letters, numbers and hyphens. Each claim needs a required behavioral check and an independent expectation. Select a distinct approved Iceblock feature for each exact match. Use JSON null without one. Include the smallest meaningful controls, false-positive checks, applicable existing commands, standards and exclusions in the plan. Check categories are `behavior`, `tests`, `build`, `style`, `lint` and `types`. List existing trusted checkers and fixtures under protected inputs or procedures. Map each new test path in `new_tests` to the absolute file containing its reviewed bytes. An unapproved new expectation returns to design.

A reviewed TDD exception names `check`, `stage` (`build` or `review`), `kind` (`already-passes` or `untestable`), `reason` and `method`. Already-passing applies only at build. Older three-field alternatives apply only to a single unambiguous build behavior. A visual exception never waives compilation, other behaviors or the other phase. Preserve passing baselines. An untestable claim remains open and needs a named skip.

For sequential TDD record one baseline and one candidate observation per behavior. Preserve the original baseline. After a different approved change passes, observe earlier passing checks again on the final candidate. This appends evidence. A repeated failure or unchanged rerun is refused. Use `observe ID --stage candidate --check NAME --compact` for a short passing receipt. New tests must match their approved references. Reconcile divergent staged content before asking for review.

## Observations

The fixed `bytes` procedure compares the exact file digest against the independent expectation. For a package, this earns only a content comparison. The runtime behavior remains open. The fixed `json` procedure compares JSON values with type distinctions. With one JSON dependency it reads a string from the entry and looks up that key in the dependency. Both use the approved content and actual resolved paths. A different loaded file or dependency cannot count even if it passes. JSON evaluation works on an immutable byte copy. Use only bounded inputs for this in-memory operation.

For a trusted external check, the worker runs a reviewed procedure in an isolated capture directory. The helper consumes evidence only and never executes the reported command. Use `method` equal to `external`. Its procedure file declares the actual canonical executable, literal arguments with an `@entry` placeholder and any `@dependency-0` placeholders, and `stdin` as null or a scoped absolute input. The expectation is the exact required stdout. For example, a reviewed test worker might run a known Python program with this procedure.

```json
{"executable":"/absolute/resolved/python3","arguments":["-IB","@entry"],"stdin":null}
```

Use one fresh directory per attempt under scratch. Place the pinned subject copy in `entry`, dependencies in `dependency-0` and subsequent numbered files, stdin bytes if declared in `in`, captured stdout and stderr in `out` and `err`. Keep this directory closed and unchanged. Record the observed argv, loaded artifacts, working directory and exit in `execution.json`. Use the public job ID or owner submission ID for the assignment.

```json
{
  "assignment":"PUBLIC_JOB",
  "stage":"candidate",
  "check":"compare",
  "argv":["/absolute/resolved/python3","-IB","/private/tmp/trial/logs/run/entry"],
  "cwd":"/private/tmp/trial/logs/run",
  "exit":0,
  "loaded":["/private/tmp/trial/logs/run/entry"],
  "stdout":"/private/tmp/trial/logs/run/out",
  "stderr":"/private/tmp/trial/logs/run/err"
}
```

A nonzero external exit is an execution error under this procedure. To establish a behavioral failure, use a reviewed measurement that completes and exposes the wrong value. The independent reviewer must observe and reproduce the actual invocation on a fresh isolated copy, including resolved runtime, dependencies and effective inputs. Report a gap if this cannot be established. Path strings and matching file snapshots cannot attest to a process or detect every substitution between reads. No receipt from an earlier attempt can stand in for a current observation.

## Completion

Use a new report file in scratch. Link it with `--report`. A build or repair needs an exact inventory and a reason for each change.

```json
{
  "assignment":"PUBLIC_JOB",
  "changes":["source/value.txt"],
  "explanations":{"source/value.txt":"Implement the approved public value."},
  "limits":[],
  "skips":{}
}
```

An independent review needs two separate readings. The reviewer inspects the real diff and counters the strongest plausible wrong result. Supply receipts only for mapped claims, keyed by claim ID with `run` and `seal`. The helper reopens each through Iceblock. Native failures remain visible even if formal coverage is missing or contradictory. Keep suggestions separate from violations and name any optional missing checks in `skips` by check ID and reason.

```json
{
  "assignment":"PUBLIC_JOB",
  "specification":{"summary":"Observed both public examples.","violations":[],"suggestions":[]},
  "standards":{"summary":"Reviewed changed paths, rules and dependencies.","violations":[],"suggestions":[]},
  "receipts":{},
  "limits":["No mapped feature."],
  "skips":{}
}
```

An honest failure remains evidence. Missing mandatory evidence, unlisted changes, an invalidated input and a changed checker require distinct handling. Review the returned phase before continuing. For an executable rehearsal, use the existing disposable CSV demo in a properly staged kit.
