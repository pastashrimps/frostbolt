# Optional Xcode adapter for Iceblock

Use this only for a trusted Apple feature whose behavior depends on a particular XCTest scheme. A Mac, an installed IDE, a Swift file or an unrelated Apple project in the same repository does not select this adapter. A portable Swift library may only need `swift test`. Browser, Python and service features keep their own checks.

Start with `iceblock scope "$PWD"` and the relevant feature. If a matching reviewed procedure is already pinned, `iceblock review "$PWD" --feature <id>` uses its exact runner. The sections below cover new setup. They do not grant authority to approve a plan, fix a failure or release software.

## Inspect without running Xcode

```sh
apple="$HOME/.codex/iceblock/adapters/xcode"
python3 -IB "$apple/prepare.py" probe "$PWD"
```

The probe only reads top-level markers. For a subproject, add `--container "client/Example.xcodeproj"` or a relative workspace or package path. A candidate is a hint. No project code, Xcode command, recursive search or file write is involved. A result of `skip` ends this path for an unrelated feature.

## Choose an applicable check

- Use full Xcode on macOS, its selected developer tools and the kit’s `.venv/bin/python`. The adapter was exercised with Xcode 27.3 and the `xcresulttool get test-results` schema version 0.5.0. Missing tools, a different selected Xcode build after review or incompatible output keep the check open.
- Choose one self-contained `.xcodeproj`, `.xcworkspace` or `Package.swift`. A package must explicitly declare the requested Apple platform, a test target and XCTest source. A project or workspace uses one matching shared `.xcscheme` with active unit tests and the referenced project definitions. Include the selected `.xctestplan` if applicable. Use relative project references in the reviewed tree.
- Choose `platform=macOS` or one explicitly selected `platform=iOS Simulator,id=<UUID>`. A simulator may start or change its own state. Only the local Mac path was exercised with a real device runtime. Use disposable simulator data. Physical devices, signing, UI suites, parameterized or retried cases, multiple destinations, skips and expected failures are outside this version.
- Review manifests, actions, scripts, dependencies and tests as executable code. A scratch copy keeps ordinary build products out of the checkout. It provides no security sandbox. Use trusted, self-contained inputs only. The command disables signing, automatic package resolution, package updates and parallel testing. Do not rely on these flags to prevent arbitrary build scripts from accessing other data.

## Prepare one new feature

Create a private plan following [estimate-plan.json](estimate-plan.json). The sample belongs only to the synthetic Counts exercise. Select an exact `feature`, relative `container`, `scheme`, `destination`, `tests`, `files` and `test_globs`. The feature ID in the command must match the plan.

List expected `nodeIdentifierURL` values for every XCTest case from a separately inspected, known-good test tree. Check them against the intended test sources and the requirement. Never derive expectations from a failing candidate. For a trusted existing bundle, read it privately with this command.

```sh
xcrun xcresulttool get test-results tests --schema-version 0.5.0 --path "$BUNDLE" --compact
```

Use regular checkout-relative files. List each source, test, manifest, resource, project definition, shared scheme and workspace file the selected test needs. Patterns such as `Tests/ExampleTests/*.swift` guard additions and removals in fixed folders. Every current match must appear in `files`. Copying is bounded to 256 explicit files, 32 MiB each and 128 MiB total. An unlisted file outside the monitored patterns is outside the tested input set. No external folders, symlinks, hidden folders or credential files belong in the plan.

Preview from the trusted checkout, setting `PLAN` to the reviewed JSON file and `FEATURE` to its exact feature ID.

```sh
python3 -IB "$apple/prepare.py" draft "$PWD" --feature "$FEATURE" --plan "$PLAN"
```

The preview writes nothing. Examine the selected tests, input inventory, destination and procedures. Only after authorization to add the project entry, run the following setup commands.

```sh
python3 -IB "$apple/prepare.py" draft "$PWD" --feature "$FEATURE" --plan "$PLAN" --stage
iceblock inspect "$PWD" --feature "$FEATURE"
```

Staging records the selected Xcode version and creates `qa/iceblock_xcode_<feature>.py` in this checkout and `procedures/<project>/<feature>/native.json` inside Iceblock. It refuses to overwrite either. It runs no tests and does not pin the procedure. The native entry is a copy of `native.py` so its bytes are included in Iceblock’s reviewed inputs. Updating the template never silently changes an approved checkout. A new checkout needs its own local review.

Have a different reviewer compare the rule, exact executable, scheme, test identities, destination, sources, thresholds, timeouts and fingerprint. Use the [standard procedure approval workflow](../../WORKFLOW.md) only after the review. If also using an independent feature profile, register and review that profile before pinning the native procedure. If an existing procedure needs to change, inspect its current record, review the changes, advance its version and obtain a new fingerprint and approval. Never replace goals to make a failing test pass.

## Read the result

```sh
iceblock scope "$PWD" --feature "$FEATURE"
iceblock review "$PWD" --feature "$FEATURE"
```

An approved run checks the current root, feature, version and inputs. It makes a private scratch copy, runs `xcodebuild test` and reads a new `.xcresult` with both `summary` and `tests`. Process status, scheme, timing, device, configuration, hierarchy, failures, counts and the exact set of cases must agree. A complete pass emits only native JSON counts, for example `{"passed":3,"failed":0,"skipped":0}`. Failure or uncertainty returns a nonzero status. Fresh records for launched builds live under `adapters/xcode/results/<project>/<feature>/<attempt>/`. A timeout or interrupted build can leave only partial records.

The result bundle, logs and JSON can contain paths, device identifiers and test data. Keep them private. Use the signed-off procedure identifier, revision and times in `result.json` to relate an attempt to an Iceblock receipt. The Iceblock seal covers its native streams and decision. The additional Apple bundle is a local diagnostic artifact, outside that seal. Retain only what the team needs.

Passing native tests without an independent feature check leaves the overall claim **UNTESTED**. A native failure or uncertain report alone is **INCONCLUSIVE**. With a calibrated independent check, two matching contradictions can support **VIOLATION** even if a native phase is incomplete. Complete agreement on reviewed examples earns **TESTED**. XCTest does not establish a general proof.

## Check the adapter

```sh
python3 -IB "$apple/test_adapter.py"
```

These standard-library tests need no Xcode installation. They exercise routing, refusal to overwrite, workspace boundaries, invalid evidence, mismatched results and synthetic simulator identifiers. For integration testing, use a disposable trusted checkout and isolated Iceblock installation. Exercise a correct implementation, a different correct implementation and a known failure with unchanged expectations. Test a changed source file before reusing any receipt. Keep generated procedures and approvals out of shared source.
