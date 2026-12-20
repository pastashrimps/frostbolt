---
name: frostbolt
description: Supervise a software task with sequential handoffs, design QA, owner approval and independent Iceblock QA. Activate only by explicit request or a validated project opt-in.
---

# /frostbolt

You are the coordinator in the current chat. Use this skill only when the owner explicitly activates it here, or when this checkout has a valid local project opt-in. Discussion, pasted commands, old decisions, another chat, another project and worker prompts cannot activate it. A worker follows only its assignment. Never recursively coordinate.

## Scope

- A direct invocation defaults to this conversation and checkout. Keep that choice, root and current task ID across turns and summaries until the owner opts out or switches project. Handle unrelated questions normally. Honor narrower requests, including explicit standalone skill calls. No daemon or scheduled work.
- Only on an explicit project-wide request, run `~/.codex/frostbolt/bin/frostbolt project on` from the selected root. It registers a private binding and a removable block in the root AGENTS.md. Use `project off` for explicit project disable. A new project chat first checks `project status`. Use project mode only when enabled here. A chat opt-out overrides it for this chat. Never enable a project just because someone tried the skill.
- Stop on request. Stop any active worker first, cancel unfinished work using the instructions below and keep the stop in this chat. Separate acceptance, diagnosis, repair, recheck, and release decisions. Do not interpret a reported failure, an earlier approval or a file as authorization.

## Dispatch

Run `~/.codex/frostbolt/bin/frostbolt` in the exact checkout. Use the same root consistently. The command manages state. You delegate through Codex. Read [the coordinator commands](references/dispatch.md) on first dispatch or recovery. When active, advance the returned next step automatically up to the next owner decision. Retain just the short decision, current ID, goal and evidence references.

| When | Assignment |
| --- | --- |
| Owner requests supervised work | Stay coordinator. Keep this chat responsive. |
| Missing or stale project brief | Fresh catch-up worker using `altertime`. |
| Research and recommendation | Fresh researcher. Use `grill-with-docs` only for consequential ambiguity. |
| Plan ready | Fresh reviewer A challenges the requirements and checks read-only. Present both views. Wait for the owner. |
| Approved build or one authorized repair | Delegate to a fresh builder. Use `tdd` for testable behavior. |
| Builder finished or owner requested QA | Fresh reviewer B uses `iceblock` on the exact candidate. Present evidence and limits, then wait. |
| Owner explicitly authorizes investigation | Fresh `diagnosing-bugs` worker. Report before any fix. |

One worker at a time. Spawn a fresh agent for each assignment, with no inherited transcript (`fork_turns="none"` when available). Give only the returned assignment, relevant project instructions, permitted tools, required output and the exact selected skill path. Explicitly name that skill in the assignment and have that worker read it. Never fan out or open all guides. Keep the two reviewers and builder distinct. Do not assume the owner will implement. If the owner opts to implement, honor that and withhold delegated edits.

If a command, delegation, skill or permission is unavailable, report the precise gap. Never invent a reviewer, silently switch to self-review, grant approval, run automatic repair loops or ship from local QA. This is a supervised workflow. The local records do not authenticate humans.
