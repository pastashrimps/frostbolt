# Set up a new Mac copy

These instructions target the macOS layout used by this stack. Inspect the trusted source first. The source folder and the installed kit serve different purposes. Avoid running reviews inside the source copy.

For the complete first review, follow [Getting started](../docs/GETTING_STARTED.md) from the source checkout.

## Requirements

Use Python 3.11 or newer, Git and a Codex host that supports local skills and independent delegation. The full deterministic benchmark also needs Node.js on a path recognized by the kit. Python and Git alone suffice for the small delivery example. Z3, Lean, Playwright and Xcode are conditional. See [the tool guide](../docs/TOOLS.md) in the source distribution.

## Check the destinations

From the top-level source folder run the first command to check the manifest and the second for a preview.

```sh
python3 -IB install.py --check
python3 -IB install.py
```

The installer refuses existing target directories, links or linked parent directories. If a target exists, stop and inspect the existing setup. Do not remove your live kit to try this copy. Use a disposable user account for a separate test.

## Install only on a fresh target

The following creates two kits, six guide folders, a private scratch directory, three command shortcuts and six skill discovery links in your own home directory. It installs no packages and changes no shell startup files or project settings. No elevated privileges are required.

```sh
python3 -IB install.py --apply
```

Use `~/.local/bin` on your PATH. This example affects only the current shell. Create a private Python environment exactly once. The package installation downloads the pinned dependencies from your configured package index.

```sh
export PATH="$HOME/.local/bin:$PATH"
kit="$HOME/.codex/iceblock"
python3 -IB -m venv "$kit/.venv"
"$kit/.venv/bin/python" -Im pip install --only-binary=:all: --require-hashes -r "$kit/requirements.txt"
"$kit/.venv/bin/python" -Im pip check
frostbolt --help
iceblock --help
iceblock scope "$kit/examples/dispatch"
python3 -IB "$kit/examples/dispatch/test_dispatch.py"
```

On a fresh machine the example has no approved scope. Native examples should run. The kit does not ship anyone’s approval. Before reviewing another project, use its own independent requirement and review the native procedure separately. The [Iceblock guide](README.md) and [workflow reference](WORKFLOW.md) explain that process.

For the optional integer adapter, keep an existing compatible binding or install the tested wheel into the new environment only. Confirm the wheel is available for your platform. A separate command-line Z3 may report a different version from the private Python binding.

```sh
"$kit/.venv/bin/python" -Im pip install --only-binary=:all: 'z3-solver==5.5.0.0'
verify-kit adapter
verify-kit python "$kit/examples/packing.py"
```

`verify-kit doctor` also checks external tools. A missing optional tool may produce a nonzero doctor exit. Read the individual lines before choosing the next check. Lean proofs need a suitable pinned toolchain and a reviewed theorem. Xcode is useful for Apple projects. Neither is required for the synthetic quality benchmark.

## Confirm routing

Open a new Codex chat and check the skill picker for all six installed guides. Skill discovery varies by host. If they are missing, verify the local discovery directory and the paths the helper expects before adapting anything. The helper reads `~/.codex/skills`. Each link in `~/.agents/skills` points to one of those guides. Keep a single copy of each guide.

For an explicit one-chat trial, request `$frostbolt` with a planning-only goal. A standalone skill can also be requested directly. Project mode is optional. Enabling it edits the selected root AGENTS.md and adds a local registration. A different checkout receives no approval from that file alone. Keep the personal block out of team commits.

See the source distribution’s [validation steps](../docs/VALIDATION.md) before relying on a new setup. In an installed copy the top-level distribution documents remain in the original source folder.

## Optional Apple features

Consult [the Xcode adapter](adapters/xcode/README.md) only for an Apple-specific XCTest target. The adapter uses the existing native counts interface and the Python standard library. It needs a working Xcode installation to run native tests. Reading the guide and inspecting markers require no Xcode execution. See [the example](../docs/XCODE.md) to compare native and independent results.
