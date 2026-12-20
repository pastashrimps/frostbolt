# Xcode as an optional QA runner

Use this adapter when the claim depends on an Apple target and its reviewed XCTest suite. For a Python calculation, begin with the existing tests, public examples and a relevant invariant. A Mac as the development machine is not by itself a reason to run Xcode.

## A small failure you can see

The exercise in [examples/Counts](../examples/Counts/Package.swift) charges three passes per prompt plus one shared preview for a valid batch of 1 to 20 prompts. The code under test is synthetic and has no dependencies outside the installed Apple toolchain. No code signing, simulator, private project, account, model or application data is required.

| Prompts | Expected, 3n + 1 | Deliberate mistake, 4n | What the test can see |
| --- | --- | --- | --- |
| 1 | 4 | 4 | A weak test accepts both |
| 2 | 7 | 8 | The smallest example that separates the formulas |
| 20 | 61 | 80 | The upper boundary also detects the error |

Two isolated Xcode 27.3 runs on Apple Silicon recorded three passes on the correct code, then one pass and two failures on the deliberately faulty variant. No tests skipped. These observations cover the illustrative Swift package, not a user application or an Iceblock-approved Apple procedure.

## Reproduce the healthy case

From the top of a trusted source copy, create a new temporary folder. The package is copied to it so that Xcode cannot dirty your source example with its workspace files. The result path must be new for each invocation.

```sh
xcode-select -p
xcodebuild -version
work="$(mktemp -d)"
cp -R examples/Counts "$work/Counts"
cd "$work/Counts"
xcodebuild -list -disableAutomaticPackageResolution
xcodebuild test -scheme Estimate -destination 'platform=macOS' \
  -derivedDataPath "$work/build" -resultBundlePath "$work/correct.xcresult" \
  -disableAutomaticPackageResolution CODE_SIGNING_ALLOWED=NO
xcrun xcresulttool get test-results summary --path "$work/correct.xcresult" --compact
```

In the temporary copy only, change the return expression in `Sources/Estimate/Estimate.swift` to `4 * prompts`. Keep the assertions unchanged. Run the next two commands separately. The test action should exit with a failure so you must still read the result bundle.

```sh
xcodebuild test -scheme Estimate -destination 'platform=macOS' \
  -derivedDataPath "$work/build" -resultBundlePath "$work/faulty.xcresult" \
  -disableAutomaticPackageResolution CODE_SIGNING_ALLOWED=NO
xcrun xcresulttool get test-results summary --path "$work/faulty.xcresult" --compact
```

The temporary folder includes build outputs and .xcresult bundles. Retain evidence that you need, then remove only this exercise’s temporary folder. On real applications check the required scheme, test plan, platform, device, signing policy and destinations. The no-signing flag above applies to this toy package.

## Inspect the optional adapter

The [adapter guide](../iceblock/adapters/xcode/README.md) explains its limits and the approval procedure. The private kit uses a native counts entry. No feature is opted in by the source distribution. The commands below read the exercise without launching Xcode, writing a procedure or modifying the checkout. Start at the top of the source distribution.

```sh
apple="$PWD/iceblock/adapters/xcode"
python3 -IB "$apple/test_adapter.py"
python3 -IB "$apple/prepare.py" probe "$PWD/examples/Counts"
python3 -IB "$apple/prepare.py" draft "$PWD/examples/Counts" \
  --feature shared-preview --plan "$apple/estimate-plan.json"
```

### What the independent checks added

An isolated copy of the installed adapter exercised seven macOS runs with test-only approvals. The figures below are observations for these fixtures, with three independent input values where the feature check was enabled. The source copy contains no approved procedures.

| Case | Native XCTest | Overall Iceblock result |
| --- | --- | --- |
| Healthy package without an independent check | 3 passed | UNTESTED |
| Faulty package without an independent check | 1 passed, 2 failed | INCONCLUSIVE |
| Standalone project without an independent check | 1 passed | UNTESTED |
| Same project inside a workspace | 1 passed | UNTESTED |
| Healthy package with calibrated replay | 3 passed | TESTED |
| Faulty package with calibrated replay | 1 passed, 2 failed | VIOLATION, native phase incomplete |
| Equivalent implementation using a reduction | 3 passed | TESTED |

The independent check used a fixed rule for inputs 1, 2 and 20. It ran a known-good control, a known fault and the Swift function twice each. Two prompts returned 8 twice against the expected 7. The two observations established a violation. The native failure kept the review marked incomplete. An alternative correct implementation earned the same result as the first.

Use LLDB for an authorized investigation and Instruments for a specific performance question. Confirm a repair with a normal test run. Keep logs and result bundles private.

[Apple testing guide](https://developer.apple.com/documentation/xcode/running-tests-and-interpreting-results) · [Command-line reference](https://developer.apple.com/documentation/xcode/xcode-command-line-tool-reference) · [Testing and performance](https://developer.apple.com/documentation/technologyoverviews/testing-and-performance)
