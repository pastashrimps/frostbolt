# Contributing to Frostbolt

Work from a trusted checkout on a feature branch. The source tree, a user's installed kits and the project under review have different jobs. Never develop against someone's live approvals, database or evidence folders.

## Change one behavior

1. State the user-visible rule, a boundary case and the strongest plausible mistake.
2. Add a failing example. Keep the expected answer independent from the implementation.
3. Implement the smallest change and repeat the check. Record any remaining gaps and assumptions.
4. Have a fresh reviewer check the proposed diff. Keep any release decision separate.

The coordinator and CLI live under `frostbolt/`. The six explicit skills are in `skills/`. Iceblock houses the execution engine, workflow, feature adapters and frozen benchmark. See [how the pieces fit](docs/WORKFLOW.md).

## Check a branch

Stage only the files you intend to share. Review the index and confirm that new files, binary assets, commands and dependencies are intentional. The manifest script reads the staged objects. It refuses tracked files that match ignore rules, unexpected binary formats and linked files. Treat it as an integrity check. It cannot verify authorship or detect every secret.

```sh
git status --short --ignored
git diff --cached --name-status
git diff --cached --check
python3 -IB scripts/manifest.py --write
git diff -- SOURCE.sha256
git add SOURCE.sha256
python3 -IB scripts/manifest.py
python3 -IB install.py --check
python3 -IB scripts/check.py
```

The last command runs installation, workflow and QA checks in temporary directories. It needs Python 3.11+ and Git. It downloads nothing. See [extended validation](docs/VALIDATION.md) for optional tools. Runtime, virtual environment, approval, evidence and diagnostic files belong outside Git. Inspect the entire staged diff before committing.

If you change a frozen benchmark fixture, preserve the old cases and document a new benchmark protocol before changing the expected data. Do not regenerate expected answers from the implementation being graded. Avoid formatting-only edits to hash-bound fixture files.

## What belongs in a public report

Use a small, synthetic example. Include the release tag, the relevant tool versions, what you expected and what actually happened. Check the proposed diff and screenshots for account names, absolute paths and unrelated project details. Leave local approvals, chat transcripts, test receipts and raw build logs out of issues and pull requests.

Keep [third-party notices](THIRD_PARTY_NOTICES.md) with adaptations. The original work remains unlicensed.
