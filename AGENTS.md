# Working on Frostbolt

Start with the [code map](CONTRIBUTING.md#find-the-change). Read only the relevant module, its tests and any contract that changes. The six guides in `skills/` are product files. Editing this repository does not activate the workflow.

- Describe one observable behavior and a realistic failure. Reproduce it in a disposable project before changing code.
- Keep the coordinator local and on demand. Preserve one worker at a time, separate reviewers, explicit decisions and read-only history.
- Use synthetic fixtures. Keep live kits, approvals, chat logs, user paths and generated results out of the repository.
- Run the focused test, then follow the [branch checks](CONTRIBUTING.md#check-a-branch) for the staged change. Report the evidence and any untested boundaries.

Keep progress and handoffs outside these instructions. Update the relevant guide when a public behavior changes.
