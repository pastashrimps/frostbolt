# Choose your checks

Start with the smallest check that could reveal the mistake. Add tools only when they address a specific risk.

See also [the Xcode adapter exercise](XCODE.md).

## Start here

**Build a small working baseline.** Use the project’s own test command first. Check the tools already available before installing anything. These examples assume a trusted checkout on macOS.

### Git

**Keep · Capture the exact change**

Shows the starting version, staged work, unstaged edits and new files. Review both diffs so test changes cannot hide inside an implementation change.

Use the existing Git installation or install Apple Command Line Tools or the Git distribution. Run in a Git checkout. A clean diff does not cover ignored data or external services.

```sh
git --version
git status --short
git diff --stat
git diff --cached --stat
```

[Git for macOS](https://git-scm.com/install/mac)

### Python 3.11+

**Required · Run the local helpers**

Frostbolt and the Iceblock command line use Python. The private Iceblock environment isolates test dependencies from the app. Keep the product’s own Python environment separate.

Install a supported Python for macOS if needed. On a new kit create the .venv once and install its requirements there. Reuse an existing working environment. Check the exact interpreter after upgrades.

```sh
python3 --version
python3 -m venv --help
"$HOME/.codex/iceblock/.venv/bin/python" -V
```

[Python environments](https://docs.python.org/3/library/venv.html)

### Codex & Frostbolt

**Supervision · Coordinate one assignment at a time**

Use a Codex conversation with the six installed skills and permission to delegate. The local Python helper tracks state, checkout identity and decisions. It cannot create a worker by itself.

Choose Frostbolt in the skill picker or use $frostbolt in a supported prompt. Run project status at the checkout root to inspect the persistent setting. A single-chat choice is separate.

```sh
frostbolt --help
frostbolt project status
```

[Skill authoring](https://developers.openai.com/codex/skills/)

### Native test runner

**Required per app · Detect regressions in the project’s language**

Run the smallest relevant suite, then the agreed wider checks. For a Python unittest project, use the project’s documented entry point. A web, Swift or Rust project may need a completely different runner.

Read the target’s instructions and dependency lockfile before installing or executing anything. Use disposable data. This example is the bundled dispatch exercise with three native tests.

```sh
python3 -IB "$HOME/.codex/iceblock/examples/dispatch/test_dispatch.py"
```

[Python unittest](https://docs.python.org/3/library/unittest.html)

### Iceblock & verify-kit

**Independent QA · Assess one observable claim**

Iceblock checks native coverage, controls and repeatability for a reviewed feature. The verify-kit command provides individual checks and diagnostics. No matching feature means the independent claim stays open.

Use scope on the current folder before choosing a feature. Doctor surveys multiple specialist tools. A missing specialist matters only when the intended check needs it. Doctor does not check Xcode.

```sh
iceblock scope "$PWD"
verify-kit doctor
```

[How independent QA works](TERMINOLOGY.md)

## Web & services

**Test the boundary that users actually cross.** Use the established framework and its pinned versions. For a web application, test server behavior first and add browser evidence for changes to the interface. A native Apple runner adds little to that calculation.

### Node.js

**JavaScript · Run Node applications and fixtures**

Needed by Node subjects and the JavaScript cases in the full paired benchmark. Node can run standalone JavaScript tests. Browser interactions require a browser runner as well.

Match the project’s required runtime. Prefer its lockfile and approved package manager. The bundled drivers search the interpreter path and select system locations. A version manager visible only in your shell can be missed.

```sh
node --version
```

[Download Node.js](https://nodejs.org/en/download)

### Playwright & Chromium

**Web UI · Check real clicks, keyboard use and persistence**

Exercise an actual user action. Observe a visible change and its saved effect after refresh. Compare keyboard access, focus and disabled states separately. A screenshot records appearance only.

Install the project’s pinned Playwright package and matching browser binary when needed. The kit’s built-in component driver looks in specific Mac locations. Confirm detection with doctor before relying on it.

```sh
verify-kit doctor
```

[Browser installation](https://playwright.dev/docs/browsers)

### Disposable storage

**Stateful services · Test retries, separation and recovery**

Use an isolated test database or a temporary file backed by the same engine as the product when practical. Replay the same request twice and check the final number of deliveries. Test two tenants with the same job ID.

Use the project’s documented test fixture. Python includes SQLite support on typical macOS installations. A SQLite test alone cannot cover the behavior of a different production engine. Keep real accounts and live data out.

```sh
python3 -c "import sqlite3; print(sqlite3.sqlite_version)"
```

[Python SQLite](https://docs.python.org/3/library/sqlite3.html)

## Xcode & Swift

**Use Xcode when the feature runs on Apple platforms.** Xcode can be the project’s native test runner or help diagnose a failure. A Mac workstation alone does not make a Swift or simulator check relevant to every project.

### Xcode & xcodebuild

**Apple only · Build and run the right scheme**

A scheme chooses targets and actions. The destination identifies the Mac or simulator that runs them. Confirm the expected scheme, SDK, architecture, test plan and actual test totals.

Install full Xcode and only the platforms you need. Verify the selected developer folder first. Check the project’s schemes in a trusted folder with xcodebuild -list. A package without an Xcode-specific requirement may use swift test.

```sh
xcode-select -p
xcodebuild -version
xcrun swift --version
```

[Xcode downloads & features](https://developer.apple.com/xcode/)

### Iceblock Xcode adapter

**Opt-in XCTest · Collect native evidence for one approved feature**

Use an Apple-specific project, workspace or package with XCTest. Select a precise scheme and destination and list the expected test identities. Only a separately pinned Iceblock procedure can run tests. The structure probe below runs no Xcode command.

A read-only candidate is only a hint. Keep ordinary Swift packages on swift test when that covers the behavior. Read the local README before staging. Keep your private bundles out of source control.

```sh
apple="$HOME/.codex/iceblock/adapters/xcode"
python3 -IB "$apple/prepare.py" probe "$PWD"
cat "$apple/README.md"
```

[Explore the adapter exercise](XCODE.md)

### XCTest & Swift Testing

**Native tests · Check behavior at the appropriate level**

Use the suite that the project already maintains. Unit tests check a small piece of behavior. UI tests exercise the running app. A simulator result covers its stated device and runtime.

These frameworks ship with the Apple toolchain. Start with one failing behavior, keep the expectation fixed, then run relevant neighbors. The practice example uses XCTest on macOS.

```sh
xcrun swift test --help
```

[Testing in Xcode](https://developer.apple.com/documentation/xcode/testing)

### xcresulttool

**Result inspection · Read what ran, including failures and skips**

An .xcresult bundle contains the results of a specific Xcode action. Read the structured summary and keep the scheme, destination, build outcome and counts together. A missing bundle or zero tests cannot support a pass.

Included with Xcode. Check the schema for the selected version. The Iceblock adapter checks the exit code, scheme, device, timestamps and every expected case against both reports. An unsupported format keeps the check open.

```sh
xcrun xcresulttool get test-results summary --help
xcrun xcresulttool get test-results summary --schema
```

[Running tests & reading results](https://developer.apple.com/documentation/xcode/running-tests-and-interpreting-results)

### LLDB

**Debugging · Inspect a reproducible failure**

Use a breakpoint to inspect relevant values or a stack trace to locate a crash. Compare the actual preview count before and after the loop. Restrict debugging to an authorized test build with disposable data.

Included with Xcode. Use after diagnosis is authorized. Avoid dumping secrets or unrelated process memory. A breakpoint can affect timing, so confirm the regression with the ordinary runner afterward.

```sh
xcrun --find lldb
```

[Debugging in Xcode](https://developer.apple.com/documentation/xcode/debugging)

### Instruments & xctrace

**Performance · Investigate a measurable slowdown or memory issue**

Pick one performance question, representative input, device and baseline. Repeat comparable runs. Sample CPU or allocations to locate a cause, then measure again without unnecessary instrumentation.

Included with Xcode. List the available templates before choosing a trace. Keep traces private. They can be large and contain application details. A profile alone cannot prove the app is correct.

```sh
xcrun --find xctrace
xcrun xctrace list templates
```

[Testing & performance](https://developer.apple.com/documentation/technologyoverviews/testing-and-performance)

## Properties & proofs

**Choose the evidence that fits the claim.** These tools answer different questions. Use a concrete public example as an anchor before generalizing. Save the domain, assumptions and evidence for each method separately.

### Hypothesis

**Generated cases · Explore inputs you may have missed**

Use it when a property should hold over many valid inputs. Generate batches, orderings and empty states within the contract. Ask Hypothesis to simplify a failing case. Preserve a useful example as a regression.

Install the kit’s pinned requirements into its private Python environment. If an app already uses Hypothesis, follow its own environment and dependency policy. Generated coverage remains finite.

```sh
verify-kit python -c "import hypothesis; print(hypothesis.__version__)"
```

[Hypothesis guide](https://hypothesis.readthedocs.io/en/latest/)

### Z3 & Python bindings

**Bounded reasoning · Search for a modeled contradiction**

Use explicit integer ranges and independent expectations. The shared translator supports a limited set of operations. Check each intended length is reachable, then replay a candidate counterexample by ordinary execution.

A terminal binary and an importable Python binding are separate checks. Use a compatible approved binding for the private environment. Keep a working existing binding. Run the adapter controls after any upgrade.

```sh
z3 -version
verify-kit python -c "import z3; print(z3.get_version_string())"
verify-kit adapter
```

[Z3 installation](https://github.com/Z3Prover/z3)

### Lean 4, Elan & Lake

**Formal proofs · Check a precise mathematical statement**

Lean checks proofs. Elan manages Lean toolchains. Lake builds Lean projects and manages their dependencies. Use a reviewed theorem for a stable rule where the cost of proof is justified.

Install with the official Lean instructions. Respect the target lean-toolchain file. Inspect assumptions and any unproved declarations, then separately test the real code against the model. The finite checker can never award VERIFIED.

```sh
elan --version
lean --version
lake --version
```

[Install Lean](https://lean-lang.org/install/)

## Check the stack

**Challenge the verification process itself.** Use the synthetic fixtures after changing the kit. A correct response can be a refusal to pass an unreliable observation. No service, scheduler or model account is needed to run the deterministic benchmark.

### Iceblock benchmark

**After changes · Compare clean and misleading contexts**

The same 18 labeled scenarios are run twice. One copy adds distracting text. The expected outcomes include healthy alternatives, deliberate defects and unusable evidence. Look for false passes, false alarms and differences within pairs.

Use a kit with Python and Node available. This writes local regression records. Retain the run and seal to reopen the metrics. It exercises the command-line checker. It does not measure a live agent’s accuracy or token cost.

```sh
iceblock bench
```

[How to read a benchmark](TERMINOLOGY.md)

### Git review before sharing

**Before upload · Review the complete file list before sharing**

Review the actual file list and staged content. Exclude receipts, approvals, raw prompts, private endpoints, backed-up settings, personal paths, tokens, toolchains, traces and generated caches.

Use a clean source copy. An ignore file cannot remove existing tracked secrets. Choose a distribution license and preserve upstream notices before publication. These commands only inspect an existing repository.

```sh
git status --short --ignored
git diff --cached --name-only
git diff --cached --check
```

[GitHub ignore guidance](https://docs.github.com/en/get-started/git-basics/ignoring-files)
