# Terminology

Choose a section or search by topic. Each term includes a concrete example and a question to ask your agent.

For the worked examples, assume one control, one selected unit and one preview token. The example uses three passes per prompt and one shared preview. Its Swift practice range of 1–20 is illustrative. Every target requires its own specification.

## Start & scope

**Which work am I authorizing?** Choose the checkout, the result you want and where agents must stop. The owner sets direction. Frostbolt keeps the next assignment small.

> Use /frostbolt in this chat only. Summarize my goal and its constraints. Bring me a plan and an independent challenge before editing.

### Skill, agent & tool

A skill gives instructions, an agent performs an assignment and a tool carries out a specific operation.

A reviewer is the agent. Iceblock’s SKILL.md describes the review. The iceblock command collects the evidence. A guide on disk cannot launch a review by itself.

> Which parts are enforced by code, and which depend on the agent following its instructions?

### Orchestration

Deciding which job runs next, what context it receives and where it must stop.

An active coordinator can ask a researcher to propose a test, then get a second opinion. The owner still chooses whether to build. Running every skill on every task spends context and blurs roles.

> Show me the next assignment, who will do it and when it returns to me.

### Quality assurance (QA)

The practices that help people prevent mistakes, find defects and decide what evidence is good enough.

Reviewer A challenges the proposed behavior. Reviewer B evaluates the finished candidate. A review may uncover a need for better evidence even if no defect has been reproduced.

> What is the highest-risk mistake here, and how will each reviewer challenge it?

### Activation

The instruction that starts a particular skill.

For one task use the skill picker or type $frostbolt in a supported Codex text interface. Saying “explain Frostbolt” asks for advice. An old task cannot silently resume.

> Tell me which skill is active, in which chat and for which folder.

### Chat mode

Supervision for this conversation and checkout.

Choose this when trying an idea. Follow-up messages keep the current task until you stop or change projects. A new conversation starts without that authority.

> Use this chat only. Leave future chats unchanged.

### Project mode

A deliberate default for future chats in one checkout.

A local registration must match a removable instruction block in the project’s root AGENTS.md. A copied block is insufficient. A chat opt-out still wins. Keep the personal block out of shared commits.

> Check project status from this checkout. Do not enable it yet.

### Manual invocation

Requesting one named skill while the coordinator stays off.

Choose Iceblock alone to inspect a saved result. Asking for a diagnosis grants no permission to repair. The slash names on the map are labels, not terminal commands.

> Use $iceblock only. Reopen this receipt without executing the project again.

### Checkout or worktree

The exact copy of a project being reviewed.

A Git worktree can share history with another folder and still have different local edits. In an ordinary folder always start from the same root. Moving or cloning a project requires fresh review.

> Confirm the root, branch, local changes and which copy I am looking at.

### Coordinator

The agent in the current conversation that manages the sequence.

It asks the local helper for the next role, delegates one job, records what came back and waits when a decision is yours. The helper stores state. It cannot launch models or authenticate the owner.

> Delegate the work and bring me the decision. I will supply design feedback.

### Scope

A precise boundary around the behavior, inputs, edits and evidence.

“Improve the estimate” leaves room to change pricing. “Explain why the total is seven, keeping the calculation and export unchanged” lets a reviewer reject an unrelated edit.

> List included behavior, excluded paths, permitted edits and the stopping point.

### Task kind

The intended path through the process.

A plan-only request closes on plan acceptance. A QA-only request can inspect an existing candidate. A diagnosis-only request returns findings. A change goes through design QA and approval before a build.

> Make this a plan-only task. Leave all files as they are.

## What to say

**How do I ask for the right kind of help?** Choose an intention and copy a starting prompt. Replace the example feature with your own. In a skill picker, select the named skill. In a text interface that uses a dollar sign, write $frostbolt, $iceblock or $altertime.

> Explain what action is authorized by my request and where you will stop.

### Explore an idea

Ask for a challenge before anyone plans or builds.

Use this when the problem is clearer than the solution. Ask for the strongest objection and what would change the recommendation.

> /frostbolt I have an idea for a new visualization system. Challenge my thinking before planning.

### Start an existing project

Resume work using the facts in the current checkout.

Name the feature. If the brief is stale, ask the coordinator to recover the relevant facts before recommending a plan.

> /frostbolt Let’s continue working on this project. Check its current state and recommend the next step. Wait for my decision before editing.

### Approve development

Authorize only the proposal that passed design review.

Use this while reviewing a specific plan and its decision ID. The approval covers the agreed change and QA. Release still requires its own decision.

> Approved for the reviewed scope. Delegate implementation using test-driven development. Bring back independent QA and hold release.

### Investigate a problem

Permit investigation while preserving the failing case.

Use after a failure or unexpected behavior. An investigator can compare the product, rule, checker and environment, then return findings.

> Find out why this is happening. Preserve the evidence and report your findings. No fixes yet.

### Request QA directly

Check one behavior without starting the entire workflow.

Name the result a user should observe. The reviewer should identify the version, checks, evidence and gaps.

> /iceblock Review the experiment-saving feature. After reopening an experiment, do its contents match the original? Report the evidence and any gaps.

### Reconsider architecture

Get an independent assessment of a design risk.

Use when the scale, cost or operating constraints have changed. For example, ask what breaks at ten times the current workload. A separate architecture review is optional.

> Have someone independently assess whether this architecture will scale to ten times the current workload. Explain the bottleneck, assumptions and trade-offs before proposing changes.

### Resume after a long break

Reconstruct the relevant context before deciding what to do.

Use when a brief is missing or unreliable. Ask for source links, unresolved choices and the last verified state. A catch-up grants no new approval.

> /altertime Catch me up on this project. Summarize what changed, what we last verified and what still needs a decision. Leave the code untouched.

## QA essentials

**What makes a check trustworthy?** A repeatable answer can still be wrong. Start with an independent expectation, try a mistake the test should catch, and decide what must happen if a required check is missing.

> Show the expected answer, how the checker detects a known fault, and what blocks approval if evidence is missing.

### Deterministic verification

The same inputs and controlled conditions produce the same decision.

Run the same revision with the same fixture, tool versions, clock and seed. The recorded decision should agree even if the run ID or elapsed time differs. A repeatable result can still rely on the wrong rule.

> Which inputs and conditions must stay fixed, and did a fresh replay reach the same decision?

### Test oracle

A rule or independent source that tells you the expected result.

For a batch of two prompts, count three passes twice and one preview by hand. The expected total is seven. Using the estimator under review to supply its own expected value would hide the mistake.

> What independent rule establishes the expected answer? Show the calculation for one boundary case.

### Regression test

A repeatable check that alerts you if a previously fixed defect returns.

A duplicate submission once created two orders. Keep a test that submits the same identifier twice and checks that exactly one order exists. Show that it fails before the repair and passes afterward.

> Which test catches the original defect, and did it fail on the broken version and pass on the repaired one?

### Mutation testing

Introduce deliberate changes in a disposable copy to see which mistakes the tests detect.

Change “at least ten” to “more than ten.” If every test still passes, try an input of exactly ten. A surviving change may also be equivalent for all valid inputs. A single planted fault is narrower than a mutation campaign.

> Which behavior-changing mutations survived? Show a missing example or explain why a change is equivalent.

### Quality gate

A condition that must be met before work can move forward.

A team can require passing native tests, evidence for the exact revision and an independent review before accepting a change. Meeting those conditions still leaves the release decision to its owner.

> What must pass before the next step, who decides, and which evidence shows that each condition was met?

### Fail closed

Withhold approval when required evidence is absent, stale or unreliable.

A build exits successfully, but its test report is empty. The reviewer keeps the check open and explains what is missing. This protects the decision without declaring a product defect.

> If the report disappears or the revision changes, does the workflow stop? What evidence would let us continue?

## Catch-up & handoff

**What does the next worker need to know?** Altertime reconstructs only what the current goal needs. A useful brief points to current evidence and separates facts from unanswered questions.

> Recover the current behavior, the requirement and unresolved decisions. Include source locations. Omit earlier approvals and unrelated project history.

### Token budget

A limit on the pieces of text and other inputs a model can process or produce.

A screenshot, prompt and tool response can all add cost. Record measured input and output usage for the same model and task. Report unknown if no measurement exists.

> Report measured token counts and what was included. Avoid estimating from line count.

### Context window

The working information available to a model in a single interaction.

Long logs, irrelevant rules and past conclusions compete with the current task. Keep a short summary and retrieve exact records when needed. A larger window does not make old information current.

> Which details do you need now and which can stay in the receipt?

### Project brief

A short record of the current behavior, evidence and open choices.

For an estimate feature, name the public button, the visible total and the rule that defines a shared preview. Record what remains unknown. A code snippet alone cannot explain the product intent.

> Give me three facts, where each came from and one unresolved choice.

### Freshness

Whether a saved fact still describes this revision and task.

An unchanged checkout can need a new brief when moving from estimate arithmetic to keyboard navigation. If files changed, recover the relevant facts before relying on the brief.

> What changed since this note, and is it about this feature?

### Fingerprint

A repeatable digest of selected files and metadata.

Frostbolt checks Git HEAD, the index, working bytes and nonignored new files. Ignored data and external services can change outside that boundary. Iceblock binds its own declared inputs separately.

> Name the inputs included in the fingerprint and anything outside it.

### Drift

A meaningful change after a baseline or approval was captured.

If a test rewrites a fixture while the reviewer runs it, two observations may describe different versions. Preserve the diff and stop. Do not clean a contributor’s edits to regain a green result.

> Show me the drift and hold the review until we know who changed it.

### Handoff

The minimal information another worker needs for one job.

Pass the goal, boundary, relevant paths, allowed actions and return format. A reviewer receives evidence locations without the builder’s conclusion. Avoid copying an entire chat into every role.

> Hand off the exact change and evidence paths. Keep the builder’s opinion out.

### Fresh worker

A distinct assignment with a new conversation context.

A new worker gets a narrow packet and the relevant project instructions. It may still see shared files. Check the actual worker ID before claiming independence. A renamed role in one chat is weaker evidence.

> Confirm who built this version and who reviewed it independently.

### Progressive disclosure

Reading details only when a decision needs them.

Begin with the feature list, open its matching guide and read the short result. Retrieve full evidence only for a discrepancy or unresolved limit. This saves context and reduces accidental reuse of other rules.

> Use the brief result first. Open the full receipt only if needed.

### Context contamination

Irrelevant information that changes a worker’s judgment.

A shipping-price ceiling copied from another app could make a valid estimate fail. A prior verdict can bias the new reviewer. Rebuild the claim from the local requirement.

> Identify the source for each rule. Remove rules imported from another project.

## Clarify & plan

**What must the software actually do?** The researcher recommends one approach and its strongest alternative. Grill with Docs handles choices that change the observable behavior. It asks one consequential question at a time.

> Recommend the smallest change. Show an example where the two interpretations disagree, then ask me to choose.

### Source of truth

The agreed authority for the behavior being discussed.

A current acceptance note can establish the preview rule. A screenshot of an old build is evidence of past behavior. When these conflict, make the conflict visible and ask for a product decision.

> Which document or owner decision takes precedence here?

### Verification & validation

Verification checks a specified rule. Validation asks whether that rule serves the actual need.

A program might correctly compute seven but give users no clue where the total came from. Verify the arithmetic and separately check whether people understand the explanation.

> Are we checking that we built the rule correctly and that we chose the right rule?

### Requirement

A statement of intended behavior from an identifiable authority.

“Three passes per prompt and one shared preview per batch” comes from a product decision. Reading today’s implementation tells you what happens now. It cannot establish what should happen.

> Quote the agreed rule in our own terminology. Where did it come from?

### Public boundary

The place where another person or system can observe the result.

Entering two prompts and reading the total tests a user-visible path. Calling an internal helper tests only its return value. A correct helper can still feed a broken screen.

> Which boundary will you exercise and what will you actually observe?

### Domain

The exact inputs and states where a claim applies.

The Swift exercise accepts integer prompt counts from 1 through 20. Empty batches, decimals and larger values need separate decisions. The real product may have different limits.

> Specify units, valid ranges, empty states and which invalid inputs need handling.

### Material ambiguity

Two reasonable readings that change an outcome or permission.

One preview per prompt and one per batch both cost four for a single prompt. Two prompts distinguish them. Resolve that choice before implementing either behavior.

> For two prompts, should we show seven or eight? I recommend seven because the preview is shared.

### Acceptance criterion

A concrete observation that would satisfy a requirement.

“The panel looks better” is hard to check. “For two prompts, show six passes and one preview, with a total of seven” gives a reviewer observable criteria and a counterexample.

> Write a pass condition I could check by looking at the result.

### Given, when, then

A short way to describe setup, action and expected result.

Given two valid prompts in a fresh batch, when I request an estimate, then I see six passes, one preview and seven total. Add persistence or refresh as separate steps if they matter.

> Write one example in given, when, then form and one edge case.

### Non-goal

Something the proposal intentionally leaves outside this change.

A wording change may leave billing, export, mobile layout and saved projects untouched. Record these before work so they stay visible as review limits.

> List what you will leave unchanged and how you will check that boundary.

### Applicable standard

A rule with a named source, edition, provision and reason it applies.

Use a keyboard-access criterion when the interface and target standard require it. An arithmetic proof cannot settle that question. Do not inherit another app’s standards just because its code looks similar.

> Which provision applies here, which evidence covers it and what is still open?

### Trade-off

The cost or risk accepted in exchange for a benefit.

A short explanation can fit a narrow screen and hide the breakdown. Expanding the detail can solve that while adding another interaction to check. Ask for a recommendation grounded in user impact.

> Recommend one option, its strongest objection and the extra check it creates.

## Design QA

**Could the wrong solution still pass?** Reviewer A examines the proposed behavior and the quality of the planned checks before editing starts. A blocking objection allows revision or a stop.

> Challenge this plan independently. Show a plausible wrong implementation, the smallest test that catches it and the assumptions we still need to decide.

### Test fixture

The controlled starting data and environment used to exercise a case.

Use two invented prompts, one control, a single selected unit and a one-token preview. Keep real customer records and private prompts out of the test. Restore a clean state before the next run.

> Can another reviewer recreate this setup with synthetic data alone?

### Design QA

Independent scrutiny of the proposed requirement and test plan.

Reviewer A tries to break the reasoning before there is new code to defend. Their output includes the strongest objection, a distinguishing example, exclusions and residual risks.

> If the implementation were subtly wrong, which test would expose it?

### Counterexample

A valid instance where a general claim fails.

If someone claims both formulas always agree, one input with seven versus eight is enough to refute it. A solver’s proposed input still needs replay against the real interface before attributing a product bug.

> Give me the smallest input where the two versions disagree.

### Boundary case

An input at or beside a meaningful limit.

For a range of 1 to 20, check 1 and 20, then nearby values such as 2 and 19. Check 0 or 21 only against a defined invalid-input requirement. Never crash a live system to observe a boundary.

> Which edge has a different rule and how will you check both sides?

### Invariant

A fact expected to remain true throughout the allowed states.

Each extra prompt increases the total by three while the batch preview stays at one. A wrong starting fee can preserve this relationship. Pair it with an independently checked starting value.

> Show one relationship that should always hold and an anchor value.

### Fault model

A plausible way the software or checker could fail.

Count a preview inside the loop, omit it entirely, display the prior total or read the wrong field in the driver. Each possibility suggests a different test. State which faults remain uncovered.

> List three plausible mistakes and the observation that separates each one.

### False pass

A pass despite a real fault or missing required evidence.

Testing only one prompt gives four for both formulas. It would wrongly reassure us about the shared-preview rule. Deliberately introduce the duplicate preview and check that the test rejects it.

> Demonstrate that the proposed check would reject the wrong version.

### False alarm

A reported defect that the claimed behavior does not justify.

A driver might select a subtotal instead of the final amount. Compare the actual screen, the rule and the recorded value. Preserve the discrepancy until the reading is explained.

> Can we reproduce this through a second, independent observation?

### Blocking objection

A flaw in the plan serious enough to stop approval.

An unresolved pricing rule, an oracle derived from the implementation or an example that cannot distinguish either interpretation requires a revised plan. Reviewer A checks the revision again.

> Return this to research and address the objection before asking me to approve.

## Approve & build

**Exactly what can change now?** A decision authorizes one bounded task on a particular starting version. For testable behavior, the builder uses TDD. Independent implementation QA begins after the builder stops.

> Approve this version of the plan, its specific edits and the agreed independent checks. Keep the expectation fixed and hold release.

### End-to-end test

A test that follows a user or system through a full defined path.

Open the app, enter two prompts, request an estimate and verify the visible total after refresh. Define where the journey ends. Mocked network calls limit the claim.

> Show the complete user journey and the final visible effect.

### Integration test

A check that multiple real pieces work together.

Feed the estimate result into the actual formatter or test Frostbolt reopening an Iceblock receipt. If one piece is simulated, record which connection remains untested.

> Which real boundaries are crossed, and which dependencies are simulated?

### Unit test

A narrow check of one small behavior in isolation.

The Swift sample calls the estimate function directly. It is fast and checks arithmetic. A displayed label could still show an old value after the function returns.

> What exactly did this small test exercise, and what did it bypass?

### Decision gate

A point where the workflow waits for your explicit choice.

The helper accepts the current decision ID and an available action. An earlier yes, a saved file or silence cannot approve a different plan. The coordinator records your words. It cannot authenticate a human.

> Repeat the choices available at this gate and the effect of each.

### Baseline

The starting code and observations recorded before a change.

Run the agreed checks on the original version. A failure already present belongs in the baseline. An unstartable environment makes the comparison uncertain.

> Show the starting revision, existing edits and failures before you build.

### Candidate

The exact proposed version being evaluated.

A branch can change while you are reading a report. Bind the test result to the candidate fingerprint and confirm no unreviewed edits arrived after the run.

> Which version does this result cover? Is it still the current candidate?

### Diff

The actual change between two versions.

Inspect files touched, deleted assertions, changed thresholds, excluded tests and generated files. A smaller failure count can come from removing tests. Compare the set of executed cases too.

> Show what changed in production code, tests and verification settings separately.

### Test-driven development

A cycle of observing a failing behavior, fixing it and keeping it protected.

Write one public test for the desired change. Run it on the baseline. Make the smallest approved change that passes. Improve structure only within scope and repeat for another approved behavior.

> Use $tdd on this behavior. Show the initial failure and the passing result.

### Red

A new test failed for the intended reason.

Expected seven, observed eight is a useful red result for the shared-preview case. A missing import never reaches that assertion. An already green test may expose a mistaken assumption.

> Which assertion failed and why is that the failure we wanted?

### Green

The focused test passes after the smallest relevant change.

Re-run the same case without relaxing its expectation, then check nearby behaviors. Green is one observation. Reviewer B still evaluates the candidate independently.

> Show me that the assertion stayed fixed and neighboring tests still pass.

### Refactor

Improve internal structure while preserving externally observable behavior.

Extracting a calculation can simplify the implementation. Changing rounding, units or input limits changes behavior and needs a new decision. Keep unrelated cleanup out of a focused repair.

> Which behavior stayed unchanged, and what evidence supports that?

## Independent QA

**How do we trust the check?** Reviewer B examines the changed files and the public behavior on the actual candidate. Iceblock uses the one procedure approved for this checkout and feature. Unmatched claims stay open.

> Run only the matching procedure. Show the native totals, the two controls, both observations of the candidate and any gaps. Keep app behavior and appearance separate.

### Continuous integration (CI)

A service that runs agreed checks when project changes are proposed or integrated.

A future CI job could run the synthetic suite in a clean environment. It would need its own dependencies, permissions and artifact handling. The supervised local stack does not create a hosted pipeline.

> Which checks are reproducible from a clean checkout, and which rely on private local records?

### JSON & schema

A structured text format and the rules describing valid fields and types.

The counts adapter expects integer fields for passed, failed and skipped. A string containing the digit three is different from the number three. Reject an unfamiliar schema instead of quietly guessing.

> Show the structured report and how you validated each required field.

### Exit code

A number a process returns when it finishes.

For a finite Iceblock review, zero indicates TESTED, one indicates VIOLATION and two covers gaps or unreliable evidence. Other software has its own conventions. A zero exit alone cannot establish your claim.

> What does this particular command’s exit code mean, and how many tests ran?

### Command-line interface (CLI)

A way to run software by typing a command with arguments in Terminal.

The iceblock command is a CLI. The option --feature selects a particular claim. A $skill mention in Codex belongs in chat. Know the working folder before running any project command.

> Tell me whether to type this into chat or Terminal and what it will write.

### Implementation QA

A fresh reviewer compares the delivered change with the approved plan.

Reviewer B checks the diff and independently observes behavior. A test report from the builder can help locate evidence. It cannot substitute for the independent role.

> Who performed the independent review and what did they observe directly?

### Native suite

Tests already used by the software project.

Examples include unittest, a project’s Node tests and XCTest. These catch project regressions. An independent requirement can still be missing or wrong even when all native tests pass.

> How many native tests passed, failed or skipped? What was the expected minimum?

### Feature profile

The approved rule and examples for one checkout and one behavior.

A profile records the claim, independent source, valid inputs, examples, known faults, exclusions, driver and guide. An estimate profile does not automatically cover its display or export.

> Use iceblock scope first. Show which feature matches and which scope is missing.

### Native procedure

The reviewed recipe for running and interpreting the project’s own tests.

It binds a runner, entry file, arguments, protected inputs, timeout, passing minimum and allowed skips. The feature profile and the procedure receive separate review. A changed recipe needs review again.

> Which command and thresholds did we approve? Did they change?

### Pin or approval record

A record tying an independent review to exact file fingerprints.

Inspect the rule and runner first. Record a real reviewer and the reviewed digest only after scrutiny. Automatically pinning whatever was just generated would defeat the review.

> Show the differences before requesting approval of a new version.

### Adapter or driver

Code that translates a test request into a real action and reads the result.

A UI driver enters a value, waits for completion and reads the total. A native adapter converts a test report to counts. If either reads the wrong field, it can mislead the reviewer.

> Show me the raw observation beside what the adapter reported.

### Positive control

A known-good specimen that should satisfy the full rule.

A version charging one preview per batch should return seven for two prompts. If this control fails, the checker, setup or reference is suspect. Do not judge the product yet.

> Did every expected good case pass in both runs?

### Negative control

A deliberately wrong specimen that should fail in a predictable way.

The duplicate-preview specimen should report eight for two prompts and four for one. A crash or an unrelated failure is the wrong signal. The declared wrong answers and affected cases must match.

> Which exact wrong answer did the checker detect? Did anything else fail?

### Calibration

Demonstrating that the checker can distinguish a healthy specimen from a known fault.

Check both controls twice in fresh executions. A checker that always says yes misses the bad control. One that always says no rejects the good one. Other fault types still need their own cases.

> If either control behaves unexpectedly, leave the candidate verdict unresolved.

### Replay

Repeating the same claim and inputs in a fresh execution.

With stable controls, observe the subject twice. Eight twice against an agreed seven is a reproduced discrepancy. Eight followed by seven warrants investigation of state, timing and inputs.

> Show both observations for the same input and revision.

### Test floor & skip ceiling

The minimum coverage required and the most omissions allowed.

A suite requiring 12 passes and zero skips is incomplete with 11 passes and one skip. A process can exit successfully even when it ran zero tests. A reviewed allowance must remain visible.

> How many tests actually executed and which skipped cases matter to this change?

## Interpret results

**How strong is this result?** Read the outcome, completeness and freshness together. Then ask what was observed, which inputs were covered and what remains untested. Each statement belongs to one claim.

> State the verdict, whether all required phases finished, whether this is still current and the largest remaining risk. Do not edit or release anything.

### TESTED

The required finite examples agreed within the reviewed scope.

The full Iceblock review needs a sufficient native signal, discriminating controls and repeatable subject results. Passing three Swift tests separately gives native evidence only. Untested inputs remain possible.

> Which examples passed, and what did we deliberately leave out?

### VERIFIED

A separate proof establishes a precisely stated claim under named assumptions.

A theorem about arithmetic on integers can cover every input in its model. It says nothing about the screen or compiler unless that link is also established. A normal finite Iceblock review cannot issue this verdict.

> State the theorem, assumptions, model and link to the actual implementation.

### VIOLATION

A reproducible contradiction between a reviewed input’s expected result and its actual output.

The recorded value is eight twice and the rule says seven. This establishes a discrepancy at the measured boundary. A product bug, a mistranslated rule or a faulty reader may explain it.

> Preserve the input and both outputs. Explain which causes are still possible.

### INCONCLUSIVE

A check was attempted but its evidence cannot support the decision.

Examples include an unexpected control, inconsistent replay, wrong tool version, changed files, timeout or unreadable output. Isolate the failing part of the measurement before asking for a product fix.

> Which part of the evidence is unreliable and what would resolve it?

### UNTESTED

The required observation or independent coverage is missing.

There may be no matching profile or procedure. The calculation may have evidence while the text on screen has none. State the missing claim explicitly, even when other tests succeeded.

> Name the absent check and the smallest useful way to add it.

### Completeness

Whether all required parts of the procedure finished reliably.

A reproduced contradiction can still be visible with complete=false if native tests failed. Address both facts. A complete run can still cover a very narrow claim.

> List missing phases and keep any established contradiction visible.

### Current evidence

A saved result still matches the relevant checkout, procedure and inputs.

An old receipt may be internally consistent after the source changes. If current is false, it is a historical result. Ask for fresh QA on the new revision before relying on it.

> Reopen the receipt and compare its identity to the current checkout.

### Witness

The concrete input and observation supporting a discrepancy.

Record the input ID, two prompts, the expected seven, both observed eights and where the answer was read. A total failure count is insufficient to reconstruct the problem.

> Show the smallest reproducible witness with sensitive values removed.

### Receipt, run ID & seal

A saved report, its retrieval identifier and a digest for checking integrity.

Keep the run ID and seal together outside the mutable report folder. Reopen the matching receipt without starting a new run. The digest detects changes relative to a retained value. It does not authenticate a reviewer.

> Show me the short evidence record and its current flag. Open private logs only if needed.

### Coverage

Which behaviors, inputs, paths or requirements were actually exercised.

A line can run without a test checking the right answer. The total could be correct while the visible text, keyboard path and exported value are wrong. Report covered and uncovered claims separately.

> Break the coverage down by calculation, display, interaction and persistence.

## Testing & proofs

**Which method matches this risk?** Start with an observable example. Choose a property, solver or formal proof when the failure mode calls for it. Keep the reasoning about a model distinct from the behavior of a running application.

> Recommend the least expensive check that could catch the suspected mistake. Name its limits and how you will challenge the checker.

### SDK & runtime

A software development kit provides build interfaces. The runtime is the environment that executes the code.

An app can compile against an installed Apple SDK while its intended simulator runtime is unavailable. Separate build success from the result of a test that actually ran.

> Did we only compile this, or did it run on the intended operating system?

### Scheme & destination

In Xcode, the scheme selects what to build and test. The destination specifies where it runs.

A macOS scheme can succeed while an iOS simulator case is absent. An unavailable device can stop a run before any assertion. Capture both settings with the receipt.

> Which scheme and operating-system destination produced these test counts?

### Toolchain

The set of runtimes, compilers, libraries and commands required for a particular check.

The Swift example relies on Xcode, XCTest and an available macOS destination. Python behavior checks need a compatible interpreter and dependencies. Record versions for the actual path in use.

> Which dependencies are essential for this check and which can I leave out?

### Example-based test

A chosen input paired with an explicit expected observation.

Two prompts should cost seven. This is the first check to add because it separates the proposed formulas. It gives no automatic guarantee for every input.

> Pick one case that fails on the most plausible wrong implementation.

### Property-based testing

Generate many inputs to challenge a rule that should always hold.

Hypothesis can generate valid batches and search for one that breaks the fixed increment. Pair the invariant with an independent example so a constant offset cannot hide.

> What property will you test, how will you generate inputs and what can the generator miss?

### Shrinking

Reducing a failing generated case to a simpler one that still fails.

A 17-item failure might simplify to two items. Keep the smallest useful observed case, the generation settings and the original failure. The result need not be a mathematical minimum.

> Preserve the simplified failure as a candidate regression example.

### Symbolic execution

Reasoning about expressions representing many concrete inputs.

Instead of picking a single item count, represent it by a constrained symbol. The bundled adapter handles a small integer subset. Unsupported syntax must remain inconclusive.

> Which operations are modeled faithfully and which are unsupported?

### Bound

A stated limit on the cases being explored.

For lengths 1 to 20, the adapter can examine each allowed length and model other integer inputs. A result cannot be extended to length 21, wrapping arithmetic or floating point without justification.

> Show the inclusive bounds, units and behavior outside the model.

### SMT solver

A tool such as Z3 that checks whether a set of logical constraints can all hold.

Ask whether any valid modeled input makes the formula disagree with an independent rule. Satisfiable gives a candidate to replay. Unsatisfiable rules it out under those assumptions. Unknown leaves the question open.

> What exact question did you ask the solver and is at least one valid input reachable?

### Vacuous success

A claim appears to hold because no allowed case could violate it.

Requiring a count to be at least two and less than one excludes every input. Show reachable examples before trusting a statement about all allowed values.

> Give me one real input satisfying the assumptions and check that each intended boundary is reachable.

### Formal proof

A machine-checked argument for a precisely defined theorem.

Lean can check an algebraic property about a cost formula. Review the statement, axioms, dependencies and any placeholders. Separately check that the deployed code implements that formula.

> Show the exact statement and all assumptions, including any unproved obligations.

### Benchmark

A controlled set of known cases used to evaluate the verification process.

The included Iceblock suite pairs 18 scenarios with two contexts. Correctly refusing an unreliable result counts as a correct decision. These deterministic runs measure the harness. They have no agent token measurements.

> How many defects, false passes, false alarms and correct abstentions were there? Which costs were actually measured?

## Diagnose a failure

**Where did the discrepancy come from?** Use Diagnosing Bugs only with explicit permission. Compare the product, requirement, adapter and environment. Preserve the original evidence. A finding ends with a recommendation for your decision.

> Use the saved evidence only. Compare the four possible causes and propose one observation that separates them. No edits or new runs.

### Stack trace

A snapshot of the chain of function calls around an error or paused execution.

A trace may show that the formatter received a stale estimate from a cache. The last visible call is a clue. Check the earlier inputs before concluding it caused the failure.

> Which frame is the first place where the actual data departs from the expected value?

### Triage

Sort a problem by impact, repeatability and the evidence available.

A wrong charge affecting saved orders has different urgency from a stale preview label. State who is affected, how often, what is at risk and whether the mismatch reproduces.

> What is the user impact and which facts make it urgent?

### Evidence-only diagnosis

Investigating with existing records and no new execution.

Reopen the sealed record. Compare the expected example with the screenshots and observations already captured. A missing screen recording remains a gap until you authorize another observation.

> Read the saved run and report what it can settle on its own.

### Reproduction

Repeating a symptom under stated conditions.

With permission, start from the captured revision and clean disposable input. Try the same public action, record actual results and compare against the driver. Avoid real billing or production accounts.

> Reproduce this one case in temporary data only. Stop after the observation.

### Product defect

The software violates a valid requirement at the actual public boundary.

The requirement says seven, a direct observation reads eight and a calibrated driver sees eight twice. Check inputs, version and units before concluding where the implementation went wrong.

> Which independent user-visible observation supports a software defect?

### Specification error

The recorded expectation conflicts with the intended rule.

The approved product policy may have changed to one preview per prompt while a test still expects a shared fee. Escalate the conflict, revise the requirement and review the new example before changing a verdict.

> Who owns the rule and which version applied when we tested?

### Checker limitation

The tool cannot faithfully observe, express or decide the behavior.

The UI shows seven but the driver reads the next row, or the solver cannot translate an unsupported loop. Preserve the gap and challenge the adapter on independent specimens.

> Can you show where the raw behavior and the reported value first diverge?

### Environment failure

A missing or unsuitable runtime prevented a fair check.

An unavailable simulator, wrong Xcode scheme or expired service fixture may prevent any assertion from running. An empty test bundle is a setup problem. Count executed tests before interpreting it.

> Did the assertion run? Show the tool version, destination and executed count.

### Flaky behavior

The same case appears to give different results across runs.

A stale cache, race, clock or asynchronous UI update can explain seven on one run and eight on another. Record the rate and state differences. Repeating until one success hides the instability.

> Report all observed attempts and what varied. Do not retry just to get a pass.

### Root cause

A supported explanation for why the symptom occurs.

A duplicate charge is a symptom. A preview fee applied inside a per-prompt loop is a possible cause. Show the evidence that distinguishes it from a display or adapter error before changing code.

> What evidence supports the cause, what contradicts it and what would falsify it?

## Repair, retest & close

**Which loop should run next?** A failed check pauses the work. Choose diagnosis, a fresh check, a revision or one authorized correction when eligible. Every return to QA ends with a new decision. Release remains separate.

> Report the old and new results side by side, name residual risks and wait for my decision. Hold release.

### Rollback

A prepared way to restore a previous working version if a release goes badly.

A source-code rollback may leave new database formats or saved files behind. Confirm data compatibility, who can act and which signal triggers the rollback before a separate release decision.

> If this goes wrong, what do we restore and what happens to newly written data?

### Revision

Return to planning because the desired behavior or scope has changed.

If the product rule changes from one preview per batch to one per prompt, the old plan and expectation no longer apply. Refresh stale context, repeat research and request a fresh design review.

> Revise the plan around the new rule. Bring it through Reviewer A before editing.

### Retest only

A new independent assessment without a product edit.

Choose this when an environment issue is resolved or a new observation is needed on the same candidate. Use a fresh reviewer. A changed checker or expectation needs its own review first.

> Authorize one independent retest of this candidate. Keep code and criteria fixed.

### Bounded repair

One specifically authorized correction and an independent retest.

The helper requires an approved change, a current reproduced violation and the appropriate decision. Review the regression case separately. An unapproved QA-only task cannot be turned into a repair by a failing test.

> Approve one fix for the reviewed case only. Rerun independent QA once and return both results.

### Before-and-after comparison

Two results tied to their respective versions of the same claim.

Keep the original witness, both revisions, inputs, expectations, controls, skips and receipts. If the rule changed, explain that change instead of treating unlike results as proof of improvement.

> Did the original failure disappear under the same rule? Was any other coverage lost?

### Residual risk

A remaining way the change could fail despite current evidence.

The prompt arithmetic may pass while offline behavior, large batches, keyboard navigation or localization remain open. Identify the likely impact and a useful next check for each important gap.

> Which remaining risk would you address first, and what would it cost to check?

### Acceptance

Your decision to close the reviewed scope with the known evidence and risks.

Acceptance can record an informed decision about unresolved work. It does not improve the verdict or publish a build. A plan-only acceptance closes without implementation.

> Accept only the reviewed calculation. Record the visible breakdown as an open issue.

### Stop or defer

End the active work or leave a decision pending without a worker running.

At a decision, wait if more time is needed. Use stop to close the task. If interrupted mid-assignment, confirm the worker has stopped before canceling its ticket. A new chat recovers facts and requests fresh direction.

> Stop after recording the open risks. Do not repair, retry or release.

### Release authority

A separate decision to distribute a change to its intended audience.

Local QA cannot publish an app, merge code or upload personal records. A release needs a separate target, version, owner approval, rollout checks and rollback plan.

> Hold release. Tell me which deployment checks are still required.
