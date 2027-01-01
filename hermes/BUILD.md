# Build and test Frostbolt for Hermes

For normal installation use the [release ZIP](https://github.com/pastashrimps/frostbolt/releases/tag/hermes-v1.6.8) and [quick start](README.md). This page is for maintainers working from a trusted Git checkout. The plugin builds separately from the root Codex installer.

## Source map

| Area | Starting points |
| --- | --- |
| Chat interception and host lifecycle | [plugin registration](frostbolt/__init__.py), [native worker bridge](frostbolt/bridge.py), [role assignments](frostbolt/roles.py) |
| Handoffs, decisions and files | [workflow](frostbolt/workflow.py), [run store](frostbolt/store.py), [workspace](frostbolt/workspace.py), [scoped access](frostbolt/access.py) |
| Verification and setup | [requirements](frostbolt/requirements.py), [procedures](frostbolt/procedures.py), [verification](frostbolt/verification.py), [setup decisions](frostbolt/setup_flow.py) |
| Desktop | [panel](src/plugin.jsx), [styles](src/style.css), [dashboard API](frostbolt/dashboard/plugin_api.py) |
| Packaging | [assembler](build.py), [runtime hashes](runtime.json), [pinned wheels](wheels.json), [installer](manage.py), [launcher](start.py) |
| Tests and examples | [suite runner](check.py), [Hermes integration](tests/hermes.py), [practice project](guide/practice-library/) |

## Assemble the ZIP

Use a full clone containing commit `cde43d9048e927c4221a2be9e99eeee2e5b65dc2` (tag `v0.6.0`). GitHub’s automatic source downloads omit Git history. The builder reads that commit locally and checks every included engine file against the plugin lock. It never reads an installed plugin or project database.

The reference build used CPython 3.14.9 with zlib 1.2.12, markdown-it-py 4.3.0, esbuild 0.28.2 and Node 24.24.0. Install build tools in a separate environment. From the repository root on a Mac with Python 3.14, Node, npm and Git available, run the following.

```sh
work=$(mktemp -d)
python3.14 -m venv "$work/env"
"$work/env/bin/python" -m pip install "markdown-it-py==4.3.0"
npm install --prefix "$work/js" --no-audit --no-fund --no-save esbuild@0.28.2
export ESBUILD="$work/js/node_modules/.bin/esbuild"
"$work/env/bin/python" -IB scripts/manifest.py
"$work/env/bin/python" -IB hermes/build.py --fetch --output "$work/dist"
(cd "$work/dist" && shasum -a 256 -c SHA256SUMS)
unzip -q "$work/dist/frostbolt-hermes-1.6.8.zip" -d "$work"
```

The setup commands download build dependencies. `--fetch` retrieves the seven fixed wheels from PyPI and checks each SHA-256 before use. For an offline build with tools installed, replace `--fetch` with `--wheels /path/to/wheels`. Keep the original wheel filenames. Choose a **new** output directory outside the checkout for every build. Output contains only the ZIP and `SHA256SUMS`.

The builder uses manifest-verified bytes. It renders the local guide, builds the panel against external Hermes/React imports, retains the licenses and checks every runtime file. Python ZIP compression depends on zlib. If a fingerprint differs, investigate the toolchain and source before changing a lock. The pinned runtime retains a few terminal blank lines and a final newline in the embedded stylesheet for compatibility with existing 1.6.8 receipts. The assembler restores those bytes in temporary files.

## Run offline checks

Use the managed Hermes Python for host tests. They require a compatible installation on this Mac and the local tools used by the relevant adapters. Set `HERMES_PYTHON` to the full path of the managed environment’s `bin/python`. The additional managed installation test uses macOS copy-on-write cloning on the same volume. Start with the extracted package.

```sh
cd "$work/Frostbolt-Hermes"
"$HERMES_PYTHON" -IB tests/integer_retry.py
"$HERMES_PYTHON" -IB check.py --jobs 2
"$HERMES_PYTHON" -IB tests/install.py --managed
node guide/practice-library/tests/test_books.cjs
```

The default runner exercises 51 package scripts and nine host scenarios using disposable homes, synthetic projects and fixture responses. Use `--group suite` or `--group host` for a subset. Use `--jobs 1` on a busy Mac. Run a failing script directly to see its diagnostics. Keep logs local. The default runner never opts in to live inference. A real-model experiment requires separate evaluation of the selected provider, workload and results.

## Change and review

Work from the [branch checklist](../CONTRIBUTING.md#check-a-branch). Stage intentional sources and refresh `SOURCE.sha256` from the index. A mismatch in `runtime.json` is a release stop. For a new runtime version, review changed plugin bytes, wheel sources, generated panel and the base engine separately. Update the package metadata, lock, [compatibility notes](Compatibility.md) and download links together. Rebuild from a fresh checkout. Compare archive hashes, unpack the result, test installation and verify the named download after publication.

Keep artifacts, wheels, user profiles, local approvals and run data outside the source tree. Documentation screenshots belong in [docs/images/hermes](../docs/images/hermes/) and must contain only synthetic data. The root manifest checks their paths, dimensions and sizes.
