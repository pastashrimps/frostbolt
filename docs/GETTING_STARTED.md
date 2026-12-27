# Getting started

This walkthrough installs the stack on a Mac, rehearses a failure in an isolated sample and then checks one behavior in an existing project. The example uses a real local checker and simulated assignments. An actual project needs Codex to delegate the work.

[Install](#1-install-the-stack) · [Practice](#2-run-a-disposable-qa-loop) · [Activate](#3-open-an-existing-project) · [Review](#4-run-your-first-project-review) · [Troubleshooting](#troubleshooting)

## 1. Install the stack

Use the [Frostbolt 0.6.0 release](https://github.com/pastashrimps/frostbolt/releases/tag/v0.6.0). Choose **[frostbolt-0.6.0.zip](https://github.com/pastashrimps/frostbolt/releases/download/v0.6.0/frostbolt-0.6.0.zip)** and compare its SHA-256 checksum with the one in the release notes. The automatically generated source archives have different checksums. If you use Git, select the `v0.6.0` tag.

For guided setup, open the extracted folder in Codex and use the [setup prompt](../README.md#give-this-prompt-to-your-agent). The manual steps below cover the same installation. Choose one path. Running setup twice will stop at the existing destinations.

For manual setup, open Terminal, type `cd `, drag the extracted folder into the window and press Return. Start in the folder containing `README.md`, `install.py` and `SOURCE.sha256`.

```sh
python3 --version
git --version
ls install.py SOURCE.sha256
```

Use macOS, CPython 3.11 or newer and Git. Codex with local skills and separate agent assignments is necessary for the supervised project loop. You can run the sample without Codex. [Xcode, Node, Z3 and Lean](TOOLS.md) are optional for this walkthrough.

Read the installer and source before running them. Run only project code, test commands and adapters you trust. A temporary home keeps test data separate, but programs still run with your account’s permissions. Compare the checkout with a trusted revision. The included checksum list detects drift within a copy. Anyone who can change both files and checksums can replace both.

```sh
python3 -IB install.py --check
python3 -IB install.py
```

Expect a verified file count, destination paths and `Preview only`. If any destination exists, inspect the current setup and stop. Never delete an existing kit to make this command pass. For a separate trial use a disposable macOS account.

**Already using 0.5?** The installer only creates a fresh installation. Finish or reconcile any active assignment first. Preserve your old kit, database, evidence and sidecar files. In 0.6, `projects.sqlite3` is read-only history. New work uses `supervised-v6.sqlite3`. Start with fresh approval and recheck project activation. [Review the separation and rollback rules](../frostbolt/README.md#data-separation-and-rollback) before switching.

### Try the demo before installing

From a trusted source folder on macOS with Python 3.11+ and Git, run these commands separately. Each creates a temporary home and needs no package downloads.

```sh
python3 -IB scripts/check.py --demo
python3 -IB scripts/check.py --demo --repair
```

The first run intentionally exits 1 after reproducing the error. The second exits 0 after one sample repair. [Compare your output](#2-run-a-disposable-qa-loop). You can stop here if you only want to try the demo.

### Install into your account

Only for an empty target, apply once.

```sh
python3 -IB install.py --apply
```

The installer creates two kits in `~/.codex` and six guides in `~/.codex/skills`. It links those guides from `~/.agents/skills` for [Codex discovery](https://developers.openai.com/codex/skills/) and exposes three commands in `~/.local/bin`. It never edits a project or your shell startup files. No `sudo` is required.

Set the command search path for this terminal. Repeat the first line in a new terminal if needed. Then make the private environment and download the pinned macOS wheels. Run one line at a time and stop on an error.

```sh
export PATH="$HOME/.local/bin:$PATH"
kit="$HOME/.codex/iceblock"
python3 -IB -m venv "$kit/.venv"
"$kit/.venv/bin/python" -Im pip install --only-binary=:all: --require-hashes -r "$kit/requirements.txt"
"$kit/.venv/bin/python" -Im pip check
frostbolt --version
frostbolt --help
iceblock --help
```

Look for `No broken requirements found`, `Frostbolt 0.6.0` and help for both commands. A successful install grants no project approvals.

## 2. Run a disposable QA loop

```sh
frostbolt demo
```

Two native tests pass. Iceblock checks five CSV examples twice, including a comma inside a quoted field. The broken parser splits that field. Expect `VIOLATION` and **exit code 1**. The sample stops before editing anything. Its files and approvals disappear when it exits.

```text
Input     "a,b",c
Expected  ["a,b", "c"]
Observed  ["a", "b", "c"]
Replay    ["a", "b", "c"]
```

Choose to run the separate repair exercise.

```sh
frostbolt demo --repair
```

A fresh copy repeats the failure, makes one repair and runs the same checks with a new receipt. Expect `TESTED` and **exit code 0**. That covers these five cases only. **Exit code 2** means the exercise could not finish. Check prerequisites before blaming the software.

## 3. Open an existing project

Open your trusted project in Codex and a terminal at its root. Leave the downloaded stack folder first. Verify the folder, revision and any work you want preserved.

```sh
pwd
git rev-parse --show-toplevel
git status --short --branch
frostbolt project status
iceblock scope "$PWD"
```

Use the Git commands in a Git checkout. For an ordinary folder, use the same exact root each time. A new checkout usually reports `"enabled":false` and `"features":[]`. This means there is no project default or approved feature yet. The scope command lists features and runs no project tests.

**One chat, recommended.** Start a fresh chat and select **/frostbolt** from the skill picker. In the Codex CLI or IDE, type `$frostbolt` to mention the skill. Paste a bounded request from step 4. Nothing in this step changes `AGENTS.md`.

**Optional project default.** To opt in across future chats in this checkout, run these commands yourself at its root.

```sh
frostbolt project on
frostbolt project status
```

Inspect the removable block in the root `AGENTS.md` and expect `"enabled":true`. Keep that personal block out of commits. There is also a private registration on this Mac. The file alone cannot activate a second checkout. Open a new chat to read the changed instructions. To undo the default, wait for active work to stop, run `frostbolt project off` and check status again. Say “Stop Frostbolt in this chat” to opt out of the current conversation.

## 4. Run your first project review

Pick one observable behavior. Replace “saving an edit” with your feature. Ask for a review without changes first.

> $frostbolt Use this chat only. Review saving an edit and reopening it. Recover the relevant project context. Have a fresh reviewer find the expected behavior, run only the relevant trusted tests and report the revision, evidence and gaps. No edits, fixes or release.

If the brief is missing, Altertime recovers it. A QA-only request then goes to an independent Iceblock reviewer. Ask what the user should see, which command ran and whether the original example would expose a mistake.

If a matching procedure exists, inspect the exact rule before asking for a run. Replace `feature-id` with one ID listed for this checkout.

```sh
iceblock scope "$PWD" --feature feature-id
```

The reviewer runs `iceblock review "$PWD" --feature feature-id --json` only for a trusted, approved match. Ask for the run ID and seal. With no match, report the project's native tests and mark the independent claim `UNTESTED`. [Review a new rule and native procedure](../iceblock/WORKFLOW.md) before relying on it. Never copy an approval from another checkout.

| Result | A good next decision |
| --- | --- |
| TESTED | Inspect the tested examples and remaining risk. Accept or ask for a wider check. |
| VERIFIED | Inspect the precise theorem, assumptions and connection to the code. |
| VIOLATION | Ask for the repeated counterexample and confirm the governing rule. |
| INCONCLUSIVE | Inspect stale evidence, controls, tool errors or unstable runs. |
| UNTESTED | Name the missing case or arrange independent review of a new rule. |

### When you want a change

1. **Propose.** “Plan one change to preserve the saved title on reopen. Have Reviewer A challenge the plan and regression example. Wait before editing.”
2. **Approve only after review.** “Approve this scope and its checks. Delegate the change using TDD, then have Reviewer B check the exact result. Hold release.”
3. **Decide after QA.** “Show the diff, native test counts, independent evidence, skipped cases and unresolved risks.” Ask for diagnosis without edits if the cause is unclear.
4. **Repair only when authorized.** For an approved change with a confirmed violation, request one scoped repair and a fresh independent retest. A QA-only task has no approved build plan. Start a proposal before editing. A new requirement needs a revised plan.

If delegation is unavailable, stop and report the gap. A test runner cannot act as an independent human reviewer. No QA result authorizes shipping.

### Continue in a new chat

Ask “Prepare a continuation for a fresh chat.” Wait for the current assignment to finish. When the coordinator offers **Continue in another chat**, copy the prompt into a new chat in the same checkout on this Mac. Confirm the goal and outstanding decision. If the task advanced, request a new prompt. A handoff alone grants no edit or release permission. [Read the eligibility rules](../skills/frostbolt/references/continuation.md).

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Command missing | Run `export PATH="$HOME/.local/bin:$PATH"` in this shell. Check `command -v frostbolt`. |
| Existing destinations | Inspect the listed files. For an existing installation, run its help commands. Never force a reinstall. |
| Missing skill | Open a new Codex session and check the picker. Confirm the link `~/.agents/skills/frostbolt` points to `~/.codex/skills/frostbolt`. |
| No matching wheel | Use a supported macOS CPython build. Keep hash checks enabled. Verify the package source and platform. |
| Empty features | Use native tests and record the independent evidence gap. No feature is approved automatically. |
| Changed instructions or stale report | Pause. Check the selected root and revision. Preserve existing instructions and get fresh evidence. |

Continue with the [map](WORKFLOW.md), [terminology](TERMINOLOGY.md) or [validation guide](VALIDATION.md).
