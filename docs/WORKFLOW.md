# How the supervised loop works

Choose one checkout and name the objective. The coordinator holds the task ID, makes one fresh assignment at a time and asks the owner for each consequential decision. This picture follows a proposed change. Planning-only, QA-only and diagnosis-only requests can end earlier.

```mermaid
flowchart TD
    Start(["Frostbolt active?"])
    Start -->|Off| Manual["Manual skills only"]
    Start -->|Chat or project| Coord["/frostbolt · Coordinate"]
    Coord -->|Stale or missing| Catch["/altertime · Recover facts"]
    Coord -->|Current brief| Scope["Check the goal"]
    Catch --> Scope
    Scope -->|Unclear| Ask["/grill-with-docs · Ask one question"]
    Ask -->|Your answer| Scope
    Scope -->|Clear| Plan["Research · Recommend a plan"]
    Plan --> A["Reviewer A · Challenge the plan"]
    A --> Approve(["Your plan decision"])
    Approve -->|Stop| Held["Pause before edits"]
    Approve -->|Revise| Revise["Revisit scope"]
    Revise --> Coord
    Approve -->|Approve| Build["Builder · /tdd if testable"]
    Approve -->|Implement yourself| Owner["Owner · Same evidence"]
    Owner --> Checks["Reconcile scope and evidence"]
    Build --> Checks
    Checks --> B["Reviewer B · /iceblock"]
    B --> Result(["Your QA decision"])
    Result -->|Diagnose| Dx["/diagnosing-bugs"]
    Dx --> Findings["Findings only"]
    Findings -->|Report back| Result
    Result -->|One approved fix| Repair["Repair once"]
    Repair --> Retest["Fresh retest"]
    Result -->|Retest only| Retest
    Retest --> B
    Result -->|Change scope| Revise
    Result -->|Accept or stop| Hold["Hold release"]
```

## Follow a loop

| Situation | Owner can say | What follows |
| --- | --- | --- |
| Ambiguous goal | “One preview for the entire batch.” | Research incorporates the answer. Only remaining material uncertainty prompts a new question. |
| Design objection | “Revise the plan. Include an example where both formulas disagree.” | Review current facts, update the plan and repeat independent design QA. |
| Reproduced discrepancy | “Diagnose using saved evidence only.” | Investigation returns findings to the owner. No fix or rerun follows automatically. |
| Need fresh evidence | “Retest this version once with no edits.” | A fresh implementation reviewer repeats the agreed checks and returns evidence. |
| Current violation on an approved change | “Authorize one repair against this reviewed regression case and one independent retest.” | One builder fixes it. A new reviewer rechecks the candidate. The owner sees both receipts, even if the retest fails. |
| Changed requirement | “The expected behavior changed. Revise our plan.” | Earlier permission is discarded. Research and design QA run again before another build. |

A plan-only acceptance ends with no edit. A blocker must be addressed or the work stopped. Accepting an implementation records the decision for that scope. Release, upload and distribution require a separate decision.

The [coordinator guide](../skills/frostbolt/references/dispatch.md) describes standby, recovery and the private writer credential. The [record formats](../skills/frostbolt/references/records.md) explain how each public check is bound to an actual target. A known coverage gap and a changed evidence source require different decisions. Only fresh authorized QA after reconciliation can clear an invalidation. Changed design inputs require independent design review first.

[Raw Mermaid source](frostbolt.mmd) · [Terms for each stage](TERMINOLOGY.md) · [Evidence levels and procedures](../iceblock/WORKFLOW.md)
