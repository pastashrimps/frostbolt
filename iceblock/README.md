# Iceblock

Use Iceblock to answer one concrete question about one feature. The Codex skill is `/iceblock`. Use `iceblock` for a complete review and `verify-kit` for the individual tools and proof adapters. The skill stays in `~/.codex/skills/iceblock`. The active toolkit, profiles, reviews, benchmarks and run evidence live together in `~/.codex/iceblock`. Only command shortcuts live in `~/.local/bin`.

## Start with one feature

From a trusted checkout, use `iceblock scope "$PWD"` to see feature IDs. Run `iceblock scope "$PWD" --feature <id>` to check the independent requirement and limits. Then use `iceblock review "$PWD" --feature <id>`. It enforces a registered native procedure, controls, two subject runs, evidence validation and the scoped decision. Unknown features stay open. The [workflow guide](WORKFLOW.md) covers new projects, the three levels of evidence, benchmark commands, and quality accounting.

## Optional Apple tests

For a trusted Apple-specific XCTest target only, follow [the Xcode adapter guide](adapters/xcode/README.md). The read-only probe suggests candidates. Only an independently pinned native procedure for this exact checkout and feature can run the adapter. Other software keeps its own testing tools.

## Try an isolated example

```sh
project="$HOME/.codex/iceblock/examples/dispatch"
python3 -IB "$project/test_dispatch.py"
iceblock scope "$project"
```

The three native tests exercise RULES.md. Fresh installs have no approved profiles. For a single sample repair, use `frostbolt demo --repair`. For the full synthetic regression suite, run `iceblock bench`. No project approvals are bundled.

## How a check earns its result

| Step | What to examine |
|---|---|
| 1. Requirement | Attribute the rule to a source independent of the implementation. Enumerate typed inputs and expected outputs, boundary conditions and exclusions. |
| 2. Decision | The trusted parent supplies only inputs and a fresh run ID to the adapter. A strict comparator checks all replies against the reviewed rule, including apparent matches. A model prediction never enters this comparison. |
| 3. Freshness | Look up the exact root and feature. Compare the reviewed bytes of the requirement, guide, runner and relevant dependencies. Check source identity before and after execution. |
| 4. Calibration | The good version must satisfy the whole contract. The faulty version must fail on exactly the declared cases with the declared results. A failed calibration blocks judgment of the subject. |
| 5. Public behavior | Exercise the chosen public boundary in fresh processes. For browser components, use actual controls and record the downstream observation and a screenshot for each input. |
| 6. History | Keep local receipts and compare compatible runs. Turn a confirmed new failure into an independently reviewed regression case before fixing it. |

| Result | Meaning | Exit |
|---|---|---|
| VERIFIED | A proof discharged the stated mathematical obligations in its stated model. | 0 |
| TESTED | The requested examples passed, subject to their stated limits. | 0 |
| VIOLATION | A named valid input contradicted the rule and reproduced in a fresh process. | 1 |
| INCONCLUSIVE | A stale contract, bad control, unstable result, tool problem or ambiguous evidence prevents a decision. | 2 |
| UNTESTED | A check or part of the intended coverage was absent. | 2 when required |

The finite example checker emits TESTED for success. The dedicated proof runner labels its individual mathematical results separately. A top-level code of zero means only that required checks for this invocation completed. Review optional gaps and skipped tests. No status authorizes release.

## Add a project without adding files to its checkout

Start from the checkout you mean to test. Read its instructions and compare the proposed change with its existing tests. If `scope` has no match, keep working with native evidence. Never use a lookalike project's guide.

```sh
verify-kit scope "$PWD"
verify-kit draft "$PWD" --feature order-export
```

The draft prints a private directory in `profiles/<root hash>/order-export`. It starts unapproved. Review these four pieces for the new target.

1. **`claim.json`** identifies the feature, monotonic version, one-line behavior and requirement. Use a precise `authority`, `id` and `text`. List independent reference files relative to the project. List implementation files separately in `sources`. Use a maintained specification or acceptance statement. Check that it actually says what the examples implement. The same file cannot play both roles.
2. **Domain and controls** belong to the claim. Use the finite `examples` array of unique `id`, `input` and `expected` records. Give `domain.input` and `domain.output` a JSON type name or a finite list of allowed values. Types include `string`, `integer`, `float`, `boolean`, `object`, `array` and `null`. Exact comparison includes nested types. List the precise faulty outputs by example ID in `faults`. Include a positive example that would distinguish an unavailable action from a correctly blocked one. Record `exclusions`. Use an empty `standards` list unless a real standard applies. Each named provision needs `name`, `edition`, `provision` and `applies_because`.
3. **`driver.json` and `assets/`** specify a trusted adapter, the timeout, three distinct specimen selectors and dependencies. Keep targets and expected values separate. Put additional driver code in `assets/`. List any toolkit support files relative to this toolkit in `support`. Declare every behavior-affecting dependency you want fingerprinted. The `tracked` policy allows new candidate code and reports its identity. The `reviewed` policy also blocks changed candidate bytes until a new review. Sources, references and assets use regular, nonlinked paths.
4. **`guide.md`** describes the public interface, disposable setup, observable effect, applicable scope, limitations and native test command. Keep it compact. The shared skill loads one guide at a time. The project index is a discovery aid. A named guide must pass the freshness check before its text is returned.

```sh
verify-kit inspect "$PWD" --feature order-export
```

Compare the printed fingerprints and the actual files with the intended behavior. Ask an independent reviewer to check the examples, mutation, exclusions and adapters. Record that person's or agent's actual identity. Supply the exact reviewed digest to `pin`. Do not pipe a newly generated digest straight into this command.

```sh
verify-kit pin "$PWD" --feature order-export --fingerprint "$REVIEWED_SHA256" --reviewer "$REVIEWER"
verify-kit check "$PWD" --feature order-export
```

On a stale result, inspect the change and raise the claim version only after review. The old approval stays in `approvals/<root hash>`. Each private check receipt includes the finite claim, runtime versions, source fingerprints, observations, control signatures, replays and limitations. The printed seal detects drift when compared with a separately retained digest. Local files and a reviewer label cannot authenticate a reviewer or stop a user with write access from replacing both code and records. Keep an independent copy of the approved digest for higher-risk work.

The approval above covers the feature contract and its driver. To include native tests and enforce the complete procedure, set up a [native procedure](WORKFLOW.md#register-a-native-procedure) for that exact checkout and feature.

## Driver interface

For `kind` set to `python` or `node`, the adapter receives the absolute project root and specimen selector as its two arguments. It starts in a fresh disposable working directory. It reads one JSON object on standard input and writes one JSON object on standard output. Use `.py` or `.cjs` under `assets/`. The input has the form

```json
{"run":"fresh-run-id","probes":[{"id":"cross-tenant","input":["a/x","b/x"]}]}
```

Return observations in that exact order. The reply for the example would be

```json
{"run":"fresh-run-id","observations":[{"id":"cross-tenant","value":2}]}
```

The checker rejects stale IDs, changed types, missing or repeated records, nonfinite numbers, extra fields, crashes and timeouts. For `kind` set to `browser`, export `load(root, specimen)` returning self-contained HTML, `ready(page)` returning a boolean and `observe(page, input)` returning a JSON value. The driver launches a new headless Chromium process per attempt, blocks external browsing and gives every probe a new browser context. Wait for an explicit completion event. Measure effects such as calls, saved state or focus. Screenshots support review. They do not decide a verdict.

The drivers execute trusted code under your account. Temporary storage, an environment allowlist and cleanup reduce accidental interference. They provide no security sandbox. Use a separate isolated environment for untrusted code. Use synthetic data because a local receipt can include inputs, outputs and screenshots. Review the files under `runs` before sharing. Records stay local until you choose to archive or remove them.

## Everyday workflow

- Before changes, run the project's fastest native checks and its narrowest reviewed feature. Reproduce a new bug through the public interface.
- While editing, keep one small failing example. Change the implementation. Rerun that example, controls and neighboring behaviors. Compare the diff for weakened tests or changed expectations.
- Before handoff, report the revision and command, the precise claim, the receipt and anything still untested. Follow the target's own release process.
- After changing the verifier, run `iceblock bench`. Review the [protocol](benchmarks/quality/Protocol.md) and rerun the tests before sharing.

## Choose evidence by failure mode

| Claim | First useful observation | Additional evidence when justified |
|---|---|---|
| A workflow survives refresh | Drive the running app and reopen the result | Repeat on supported browsers and keyboard paths |
| A service handles duplicate requests | Replay against the public endpoint with a disposable database | Exercise retries and concurrent schedules |
| A parser preserves values | Round-trip independent examples | Generate malformed inputs and boundary cases |
| An integer cost obeys a bound | Compare hand calculations with ordinary execution | Symbolic execution with an explicit domain and a checked theorem for the formula |

Choose the arithmetic actually used by the application. Wrapping integers, floating-point calculations, timing and concurrency need different models. No project's maximum, fixture, standard or verdict is a default for another.

## Reuse the bounded adapter

```sh
verify-kit adapter
verify-kit adapter --json
verify-kit python ~/.codex/iceblock/examples/packing.py
```

The example has 0–40 parcels and a rate of 2–9 cents. A fixed 5-cent fee gives a ceiling of 365 cents. Its rule and fixtures are local to [examples/packing.py](examples/packing.py). To build a different check, supply these pieces to `iceblock_bounded.check` through `verify-kit python`.

1. A `Scope` identifying the project, claim, reference and inclusive sequence lengths. Resource limits reject oversized requests before checking. Set explicit limits for the task.
2. A trusted, source-backed Python function on plain data. Supply symbolic integer names. The function must return a named dictionary of integers.
3. A builder returning a `Path` per length. Give the function's input mapping, admissible constraints, independent expected fields and optional ceilings or a known reachable example. Model record fields with mappings, plain sequences with `Items` and absence with `None`. Pass the supplied symbolic variables through unchanged. Keep the expectation independent of the code under test.
4. A callback running ordinary Python on a concrete assignment. Compare all translated outputs. If there is a candidate, replay independently through the real public interface before calling it a violation.

The translator covers straight-line local assignments, integer addition, subtraction, multiplication, two-argument minimum, length, sequence presence and a single unfiltered generator summing an integer literal or an item-independent variable. It performs one addition per iteration at the enumerated length. Symbolic lengths can be read but cannot drive iteration. Filters, element-dependent computations, arbitrary calls and unmodeled branches are outside this subset.

A new context belongs to each invocation. Each length gets its own solver. An unreachable length, excluded reference point, invalid scope, unknown answer, unsupported expression or mismatched translation raises `Inconclusive`. Success covers the declared model and fields. Neither sample agreement nor a solver result proves the interpreter itself correct. Run untrusted software only in an appropriate separate sandbox.

[Setup](SETUP.md). The historical riptide-claim format and riptide_bounded import remain for compatibility.
