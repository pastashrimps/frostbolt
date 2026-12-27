# Where files go

These examples use the default Codex layout. The ~ symbol means your home folder. Actual locations depend on your installation.

A source distribution should omit machine-specific records, archives, approvals, dependencies and deployment files. Placeholder names stand for variable parts of paths. Tool-specific writes depend on the runner. See [the project README](../README.md) for installation.

## Skill installation

**Which files tell a worker what to do?** The six guides are installed once. Reading them does not make six folders for each project. Each guide has a SKILL.md and an agents/openai.yaml file. The Codex setting disables implicit invocation.

### `~/.agents/skills/`

**Skill discovery**  New installations link each of the six guides here to its source in `~/.codex/skills/`. Other skills are untouched.

### `~/.codex/skills/frostbolt/`

**Source**  The supervisor. Its references cover [commands](../skills/frostbolt/references/dispatch.md), [record formats](../skills/frostbolt/references/records.md) and [moving to a new chat](../skills/frostbolt/references/continuation.md). Its agents/ folder contains the skill picker metadata.

### `~/.codex/skills/altertime/`

**Source**  Catch-up instructions. The coordinator stores verified source references separately from task notes. No separate notes directory is required here.

### `~/.codex/skills/grill-with-docs/`

**Source**  Clarification instructions. A material question and the owner’s answer are recorded with the task.

### `~/.codex/skills/tdd/`

**Source**  Test-first instructions. Approved tests and implementation changes go to the target project.

### `~/.codex/skills/iceblock/`

**Source**  Independent review instructions. The checkers and results live in the separate Iceblock kit.

### `~/.codex/skills/diagnosing-bugs/`

**Source**  Investigation instructions. The coordinator records the short findings. This skill grants no edit authority.

### `~/.local/bin/`

**Local setup**  Shortcuts named frostbolt, iceblock and verify-kit point to their installed launchers. Recreate the links on a new machine.

## Coordinator & project

**Where do decisions and edits go?** The coordinator saves compact task state outside the product. A project-wide opt-in has one additional effect in the selected checkout. Manual skill calls do not turn on project mode.

### `~/.codex/frostbolt/`

**Private state**  The first 0.6 write creates supervised-v6.sqlite3. It holds project registrations, reference paths, immutable revisions, worker identities, observations, incidents, decisions and evidence references. A neighboring 0.5 projects.sqlite3 is historical and read-only. SQLite may create temporary journal or sidecar files here. Reading project status on a fresh install need not create the database.

### `~/.codex/frostbolt/bin/`

**Source**  The frostbolt launcher starts the state helper for a single command. It never starts a background service.

### `~/.codex/frostbolt/lib/`

**Source**  Checkout identity, the state machine and evidence checks. A read-only stage can still read these helpers.

### `~/.codex/frostbolt/tests/`

**Source**  Synthetic workflow and integration tests. Tests use temporary copies. Their results do not approve real projects.

### `~/.codex/frostbolt/<task-artifact>/`

**Optional private**  An optional task-specific location for evidence too large for a short note. Its name is chosen per task. There is no mandatory subfolder for every turn.

### `<checkout>/`

**Project opt-in**  Only project on and off manage the removable block in root AGENTS.md. The writer may briefly use a .frostbolt-* file here. A copied marker cannot authorize the project without the matching local registration.

### `<checkout>/<approved paths>/`

**Project edits**  Only the agreed builder or repair changes product files, tests or documentation. Paths depend on the plan. Research, design QA, ordinary catch-up and evidence-only diagnosis leave product files alone.

### `<checkout>/qa/iceblock_xcode_<feature>.py`

**Apple opt-in**  Only explicit staging creates this reviewed native entry. A preview writes nothing. The file is bound to one procedure and receives its exact inputs from Iceblock. It cannot approve itself.

### `<checkout>/<runner outputs>/`

**Tool dependent**  Native tools can write .build/, build/, .pytest_cache/, .hypothesis/, __pycache__/, snapshots or similar state. During supervised work direct such output to declared scratch outside the covered inventory. Inspect drift and preserve unrelated edits. No .iceblock/ project folder is required.

## Verification software

**What makes up the verification kit?** The reusable code sits beside machine-specific files under ~/.codex/iceblock/. Select source files deliberately when sharing. Copying the entire folder would also copy private evidence.

### `~/.codex/iceblock/`

**Mixed**  Contains verify-kit, routing.py, adapter_checks.py, requirements, setup and workflow guides. A local installation can also contain private tests and run history.

### `~/.codex/iceblock/bin/`

**Source**  The iceblock launcher provides the full review, evidence, scope, setup and measurement commands.

### `~/.codex/iceblock/workflow/`

**Source**  Procedure validation, native execution, drift detection, combining results, reporting and metrics.

### `~/.codex/iceblock/engine/`

**Source**  Finite contracts, control calibration, drivers, comparison and receipts. The optional browser driver also lives here.

### `~/.codex/iceblock/shared/`

**Source**  The reusable integer translator lives in iceblock_bounded/. The historical import remains for compatibility.

### `~/.codex/iceblock/adapters/xcode/`

**Optional source**  The Apple test adapter includes the read-only probe, staging helper, native runner, tests, sample plan and setup guide. It stays idle for unrelated features.

### `~/.codex/iceblock/.venv/`

**Local setup**  Private Python environment, bin/, lib/ and installed dependencies. Recreate it on the destination machine. Keep it out of Git.

### `~/.codex/iceblock/examples/`

**Source**  Small independent examples and a driver template. The dispatch/ exercise includes its own rule and native tests.

### `~/.codex/iceblock/checks/`

**Source**  Tests of the verifier itself. Use synthetic fixtures to check a new adapter before trusting it with project evidence.

### `~/.codex/iceblock/benchmarks/`

**Mixed**  The generic quality/ protocol, programs and frozen case design are shareable source. Other folders can contain prior studies, local bindings, model outputs and archived inputs. Keep those separate.

## Rules & evidence

**What is written when a feature is checked?** Here <project> is a digest of the canonical project path. <feature> is the exact behavior ID. <run> identifies one execution. A digest can identify a record without making it private. The contents may include paths and inputs.

### `~/.codex/iceblock/profiles/<project>/<feature>/`

**Private setup**  verify-kit draft creates claim.json, driver.json, guide.md and assets/ for the observer. This draft is inactive until independently reviewed. A normal QA run never approves it automatically.

### `~/.codex/iceblock/approvals/<project>/`

**Private setup**  Explicit feature approval writes an index, versioned review records and a lock file. Keep approvals local. A different checkout needs its own inspection.

### `~/.codex/iceblock/procedures/<project>/`

**Private state**  The project review lock coordinates one run at a time. A .drift.json marker can block new checks if a monitored checkout changes unexpectedly.

### `~/.codex/iceblock/procedures/<project>/<feature>/`

**Private setup**  iceblock draft creates native.json. An explicit pin writes current.json and reviews/<digest>.json with the reviewed command, thresholds and fingerprints. Review locks may also be present.

### `~/.codex/iceblock/evidence/<project>/<feature>/<run>/`

**Private evidence**  The parent review stores report.json, seal.json and nonempty native.stdout or native.stderr logs. Keep the run ID and seal together. Reopening a receipt reads saved evidence without rerunning the product.

### `~/.codex/iceblock/adapters/xcode/results/<project>/<feature>/<attempt>/`

**Private evidence**  Each launched Apple test gets its own build.log, result bundle and, when available, structured summaries. Match result.json to the revision and procedure in the Iceblock receipt. Never upload these logs or machine identifiers with source code.

### `~/.codex/iceblock/runs/<project>/<feature>/<run>/`

**Private evidence**  The linked checker record holds the finite claim, controls, fresh observations, witnesses, report and seal. A browser run can add screenshots. Parent and child IDs can differ. Individual local proof runs use proof-<variant> here.

### `~/.codex/iceblock/runs/quality/<design>/<run>/`

**Private evidence**  iceblock bench writes per-trial JSON, a combined report and seal. These are results of synthetic paired checks. No live project is approved.

### `~/.codex/iceblock/scratch/`

**Temporary**  Fresh qa-*, run-* and matrix-* directories hold isolated home, temp, cache, Hypothesis or trial data. Normal completion cleans temporary working areas. A killed process can leave remnants. Isolation here is not a security sandbox. The Apple adapter copies reviewed files into qa-*/input and puts derived data in qa-*/build. Iceblock discards that scratch directory after the attempt.

## History & sharing

**What belongs outside a public repository?** These are optional artifacts, local history and working material. The normal task loop does not regenerate all of them.

### `~/.codex/iceblock/records/`

**Local history**  Earlier manual exports and optional specialist reports. Inspect for real identifiers and evidence before any sharing.

### `~/.codex/iceblock/reviews/`

**Local history**  Independent reviews, scripts and diagnostic material from earlier work. Separate from procedures/<project>/<feature>/reviews/.

### `~/.codex/iceblock/reports/`

**Local history**  Generated walkthroughs, comparisons and earlier study results. Reports can include private file paths, prompts or sample outputs.

### `<workspace>/<export>/`

**Shareable source**  Keep a separate source export with code, guides, examples and licenses. Exclude personal paths, dependencies, approvals, state databases, logs and run records. A source copy cannot authorize a feature.

### `~/.codex/iceblock/archive/`

**Private backup**  Previous versions, historical environments, installation records and old studies. Never treat this as an active skill directory.

## External tools

**Where can other tools write?** These are common Mac locations, outside the workflow’s direct control. Exact destinations depend on the installed toolchain, environment, project instructions and command flags. Review each native runner for its own files.

### `$TMPDIR/`

**Temporary**  System temporary files and isolated tests. macOS commonly resolves this under /private/var/folders/ or uses /private/tmp/. Paths change between sessions.

### `~/.elan/`

**Toolchain**  Elan stores Lean releases in toolchains/ and launchers in bin/. A project can also use .lake/ for its build files. These are separate from the Iceblock environment.

### `~/.cache/codex-runtimes/`

**Toolchain**  Some Codex installations supply a Playwright package here. A Homebrew installation may instead supply it under /opt/homebrew/lib/node_modules/. Keep runtime packages out of the source copy.

### `~/Library/Caches/ms-playwright/`

**Toolchain**  Playwright-managed browser binaries on macOS. Download a compatible build for each runner that needs one.

### `~/Library/Developer/Xcode/DerivedData/`

**Optional Apple**  A common default for builds, indexes and test logs. Override derived data and the .xcresult bundle path per test run when using xcodebuild.

### `~/Library/Developer/CoreSimulator/`

**Optional Apple**  A common simulator state location. Device data can be large or sensitive. An ordinary Python calculation needs no simulator.

### `<chosen-output>/`

**Optional Apple**  Explicit .xcresult bundles and .trace captures go to their selected destinations. Choose a fresh private output folder outside a monitored checkout. Record what must be retained before deleting disposable data.
