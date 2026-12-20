# Which skill should I use?

For a supervised change, select **/frostbolt** in Codex. Give it the goal, the behavior you expect and the scope you want. By default this covers the current chat and checkout. Frostbolt calls in one skill at a time, only when the work needs it.

| Skill | When it helps | Example request |
| --- | --- | --- |
| [/frostbolt](frostbolt/SKILL.md) | Coordinate a change | “Plan an export feature. Bring me the design review before editing.” |
| [/altertime](altertime/SKILL.md) | Recover missing project context | “Check what changed since the last review. Flag anything you can’t confirm.” |
| [/grill-with-docs](grill-with-docs/SKILL.md) | Resolve an unclear requirement | “Should exports include hidden columns? Check the spec, then ask what’s missing.” |
| [/tdd](tdd/SKILL.md) | Build an approved behavior | “Start with a failing test for a quoted comma. Implement the agreed rule.” |
| [/iceblock](iceblock/SKILL.md) | Review evidence independently | “Check a quoted comma against the CSV rule. Report gaps and leave the code alone.” |
| [/diagnosing-bugs](diagnosing-bugs/SKILL.md) | Investigate a failure | “Find where the extra column appears. Report the cause before proposing edits.” |

Outside an active Frostbolt session or an explicitly enabled project, choose a skill directly to use it alone. Running a check grants no permission to fix a bug or release a build.

[Activate in one chat](../docs/GETTING_STARTED.md#3-open-an-existing-project) · [Follow the loop](../docs/WORKFLOW.md) · [Repository overview](../README.md)
