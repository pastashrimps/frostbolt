# Frostbolt for Hermes

Start in one local chat. Frostbolt gives each worker one assignment, keeps track of the handoffs and stops when it needs a decision. Iceblock turns supported parts of your request into checks. You can read what each check measured and what it missed.

This guide accompanies plugin **1.6.8** and the bundled **Frostbolt 0.6.0** engine. Screenshots show the plugin with simulated project data. For setup and removal, see the last section.

## Your first project

```text
Frostbolt: autopilot web Build a reading list with a title field and an Add book button. Start with an empty list. Add a trimmed title on click. Ignore blank or whitespace-only titles. Each duplicate title can be marked finished independently.
```

1. Launch Hermes Desktop with **Hermes · This device** and the default local profile. Open a **New chat**. Select a local oMLX chat-completions model.
2. Paste the message above. That’s the whole setup for this project. You can also open **Frostbolt** in the right pane, choose **Private Autopilot** and **New project**, enter your goal or choose **Use the reading list example**, then choose **Start in this chat**.
3. Open **Run map**. Watch the team check the files, plan, design tests and challenge the plan. Each worker has a separate assignment. No group chat, second conversation, flow editor, test registration or scheduling is needed.
4. During a run, use the pane to **Steer**, **Pause after this worker** or **Stop**. The ordinary composer may be busy. Autopilot can use a reviewed layout and proceed after a clear private plan review. For a new project, a reviewer can request one revision to the tests before coding. The goal stays fixed, the old plan stays in the history and a fresh reviewer must explicitly clear the objection. Unresolved concerns, questions, changes of scope and interrupted handoffs come back to you.
5. At **QA decision**, open **Evidence → Checks → Expected and observed**. Look for a real interaction, such as entering a title, pressing the button and counting the resulting books. Read **Verification procedure** and **Coverage gaps**. Check the **Diff** before accepting.
6. Decide whether to **Retest only**, **Diagnose**, **Revise plan**, **Stop** or accept the result. Accepting a new project or private copy saves it under `~/Frostbolt Projects`. **Show in Finder** reveals the folder. Frostbolt never accepts, publishes or deploys a project by itself.

**What should I ask for?** Describe the result and an edge case in everyday language. For example, “Make a reading list. Never add a blank title, and let me finish two books with identical names separately.” To test spaces exactly, Iceblock can compare the raw saved text against the expected value. The symbol ␠ in a test step means a space.

**Prefer to approve the plan?** Replace `autopilot` with `start`, or use **Plan & build**. Test design and one draft correction are on by default in either workflow. Type `Frostbolt: status` to get back to the current decision. The `Frostbolt:` prefix directs Hermes to this plugin. Ordinary messages remain normal conversations.

![The reading list example fills the goal and selects a single-page web app](../docs/images/hermes/start.png)

*The example above uses Plan & build. Choose Private Autopilot to match the chat command.*

## Who hands off to whom

| Stage | Automatic work | When you act |
| --- | --- | --- |
| Draft plan | Altertime collects current facts when needed. A fresh Planner proposes a change, its checks and limits. | Answer a question if a real ambiguity blocks the plan. |
| Test design | The Test designer proposes examples and precise rules where appropriate. The controller validates and freezes the checks. | Inspect the proposed cases with `Frostbolt: tests`. |
| Review plan | Reviewer A looks for a plausible wrong implementation that could pass the proposed check. | A blocking objection requires a revision or a stop. |
| Plan approval | The proposal, expected results and allowed files are frozen. Private Autopilot can proceed when the reviewer has no blocking objection. | With **Plan & build**, approve, implement it yourself, revise or stop. A plan-only job ends here. |
| Build change | The host records a baseline. A Builder drafts the files. Iceblock can request one draft correction, then the host checks scope, writes the approved files and measures them again. | Stop if necessary. If you chose **I’ll implement**, edit only the named files, then choose **Submit for QA**. |
| Independent QA | Reviewer B receives the candidate, original source and independent observations. It checks the requirement and code quality separately, without the builder’s verdict. | Review evidence, findings, suggestions and uncovered behavior. |
| QA decision | The coordinator presents only actions valid for the current evidence. | Accept, request more evidence, revise or stop. A qualifying failure can also offer one repair. |

The plugin follows the coordinator’s recorded next step. It creates a new native Hermes worker for each assignment. Workers may use the same model. Their separation comes from their assignments and context. A single worker slot is shared across this plugin’s local projects. Other chats can have projects waiting for decisions.

**Automatic handoffs** are on by default. They stop at your decisions, a question, a blocker, a limit or an interruption. **Automation → Manual handoffs** pauses between workers. You can also choose **Checks and handoffs → Pause between workers** before starting. Changing back to automatic while paused still requires **Continue**. Each worker has its own 60-minute limit. Starting with manual handoffs also skips the automatic test designer and draft correction. File checks, source checks and applicable registered procedures remain available. Pausing, revising, recovering or handing off a project never replays a delegated plan decision.

![Run map at plan approval with a reviewer asking about duplicate titles](../docs/images/hermes/run-map.png)

*In this plan the checks only look for a label. Ask for an interaction that adds the same title twice, marks one copy finished and leaves the other unread.*

### How much does the next worker receive?

One conversation runs the project. The coordinator records the current goal, file scope, checks and decisions. It hands a fresh Hermes worker a single assignment. A worker can make several model calls and keep its own working history. A new worker does not inherit its predecessor’s conversation.

Open **Run map** and select a stage. **Initial brief** shows the character count of the project data prepared for each worker. The first delivery is capped at 7,900 characters. Instructions, tool definitions, responses and later file pages also use tokens. A character count alone cannot tell you the total input tokens. Long evidence and large files can arrive in smaller pages. An incomplete required review blocks automatic progress.

**Choose a useful unit of work.** Give the team one feature with an observable result. Let a worker fetch the files and test evidence it needs. On a large app, add another feature once you have checked the previous one. Time limits, context limits and the scope you approve are separate.

**Where to find the files.** In the default local profile a new private project lives in `~/.hermes/plugin-data/frostbolt/runs/<run-id>/project/`. Its review data and receipts sit alongside it. The private Iceblock procedure, run history and checks stay in Hermes. Accepting exports the tracked project files to `~/Frostbolt Projects/<name>-<id>/`. A normal test file written as a tracked project deliverable travels with the project. Ask for a test suite in the repository if you want to run it outside Hermes. For in-place work, approved edits go directly into the chosen checkout before the final decision.

## Watch and steer

| Control | What it does |
| --- | --- |
| Run map | Shows the live stage, previous assignments and your next action. Expand with the diagonal arrows. |
| Steer this worker | Send one short note about the current assignment. Desktop offers a 10-second window at the start of the handoff. **More time** gives 80 seconds from that click, once. **Skip wait** continues immediately. |
| Pause after this worker | Lets this worker finish, then holds the next dispatch. Enter optional guidance before **Continue**. Use this if the worker is already finishing. |
| Activity | Distinguishes queued, sent, picked up and unconfirmed notes. Pickup confirms delivery. Inspect the result to see whether the worker followed it. |
| Evidence | Shows the source checks, receipts, diff, plan revisions and QA reports. Earlier reports are historical. |
| Stop | During a worker, requests a confirmed stop and discards its late answer. At a decision, **Stop project** closes the run with its existing evidence. It does not undo previous writes. |

**When a local worker takes a while**, the elapsed clock measures time on this assignment. The steering window can close long before the answer arrives. **More time** extends the opportunity to steer. Each native worker, including a second test designer or a draft repair worker, gets up to 60 minutes from the time the assignment is ready. A worker that finishes early can hand off immediately. Only the host starts a fresh clock for the next assignment. At that limit Frostbolt asks Hermes to stop, waits for confirmation and discards the late answer. An interrupted assignment has no passing result. Use **Activity** or `Frostbolt: status` in the original chat. If Hermes cannot confirm a stop, wait for the host to finish before using **Check recovery**. A new chat cannot take over an occupied worker slot.

**For automatic tests**, leave automatic handoffs on through test design. Pausing the planner before it calls a helper can leave you with just the planner’s checks. Read the proposed procedure before continuing.

Try telling Reviewer A, “Use two books with the same title. What if marking one actually marks both?” That note stays with this assignment. To change a requirement for all future work, use **Revise plan** and give the complete revised objective. Start a new project if the authorized files must change.

![The compact live worker panel with time, guidance and pause controls](../docs/images/hermes/steer.png)

## Automatic test setup

**Start with the work you want done.** You can create a new project with the first example or ask for a review of a folder you already own. Replace the folder in this message with yours. You can also choose **Review project** and pick a folder in the pane.

```text
Frostbolt: qa ~/Documents/practice-library
```

1. Frostbolt indexes a private copy. It reads the names, manifests and supported test files without running setup commands. If you are starting from scratch it also looks at newly generated files before QA.
2. Iceblock chooses source checks, isolated examples and any supported properties or proof checks. Those run under the normal project workflow. Use `Frostbolt: setup` to inspect the tools, test entries and gaps.
3. If it finds a supported project test that needs permission, Hermes shows **Allow these project checks?** Check what will run, where and why. Choose a button or send the exact reply printed in this chat. The code belongs to this request and expires after 30 minutes. You never need to create a test ID or choose a command to get this prompt.
4. When you approve, Frostbolt prepares the local test environment, runs the selected checks and continues with the next worker. **Evidence → Checks** shows test counts, gaps and receipts. **Retest only** measures the same revision again with fresh copies. A new plan or changed test requires a new decision. No permission is saved for another project.

### Which button should I use?

| Button | What you authorize |
| --- | --- |
| Run offline checks | The listed checks run in a temporary macOS sandbox with network access blocked. The grant covers this round, fresh retests and any listed implementation targets. If downloads were also offered, choosing offline alone skips checks that require them. |
| Fetch packages and run | The downloader sends only listed package identities to their public registries. Never approve confidential names. Downloads are checked and kept with this private run for reproducible retests. Test processes remain offline. The plugin does not install packages into your repository or global environment. |
| Allow trusted Mac build | Swift and Xcode can run project code with your account permissions, including access to files, services and the network. Approve only trusted projects. This is a separate decision for the measured files. Any edit requires new permission. |
| Skip extra tests | Continue with the normal checks and disclose the gap. Skipping does not disable previously authorized recurring checks in an original checkout. |
| Refresh request | Inspect the setup again after expiry. Use the new code. The earlier code will no longer work. |
| Stop project | End the run. Stopping preserves existing files and evidence. |

### What can it prepare?

- **Python.** An offline copy of pytest runs recognized pytest and unittest files. Iceblock makes its private Hypothesis and Z3 modules available. It checks compatible local pure-Python wheels first. Exact public pins may be offered for download. An unresolved dependency, incompatible version or unlisted dependency stays visible as a gap.
- **JavaScript.** The plugin can run explicit `node:test` suites. It recognizes specific locked Vitest, Jest and Mocha commands. It uses verified npm archives and skips package install hooks and custom scripts. Projects that depend on install hooks or unsupported native binaries can remain untested.
- **Other projects.** Go modules, Cargo targets and compatible Lean Lake packages have offline drivers. Some Python, Node and shell scripts that emit test counts also qualify. Swift Package tests and shared macOS Xcode test schemes have a separate trusted-build prompt. A successful Lake build by itself proves no theorem.
- **Limits.** These checks depend on compatible local tools. A missing compiler, unsupported framework, changed dependency or unsafe setup becomes a coverage gap. Frostbolt does not silently install system tools, request administrator access or guess a shell command. A partial selection may lack the files needed for package testing. Whole-project review is the default.

## What Iceblock can check

### How a feature earns TESTED

In a new private project or copy, keep automatic testing and handoffs on. A test designer first proposes expected results from your request. The host freezes those expectations before the build. For eligible behavior, the host creates a complete Iceblock procedure for this run. Use **Evidence → Checks → Verification procedure** or send `Frostbolt: procedure`. Inspect which parts of your request have a linked case, how the checks run and any limits. A quotation links an example to a requirement. It cannot establish that the model understood it.

1. **Check the design.** The Test designer and Reviewer A can catch missing boundaries before the builder starts. For a new page, the plan lists the selectors and keys that browser checks depend on so the builder can implement the agreed interface. A disabled button needs a disabled-state assertion. Trying to click it as if it worked can leave the result inconclusive.
2. **Run the tests.** Frostbolt uses the plugin’s fixed, version-checked adapters for the supported examples. It registers them automatically in the private run under an explicit machine policy. The builder cannot edit the procedure. No one signs on your behalf. A shell command, dependency install or script supplied by the project needs its own authorization.
3. **Check the checker.** Iceblock exercises healthy and deliberately wrong control data, then repeats the actual observations. The native check must run its required cases with no skips. For a website it tries the journeys at phone width. For a function it checks that the calls return usable values. These checks use the same adapters and can share blind spots. A control failure stops a pass.
4. **Read the verdict.** The host keeps the exact inputs, recorded observations, current revision and sealed Iceblock receipt together. Large data checks can produce several receipts. A reproduced difference is a failure. Missing measurements and untested parts stay visible. If there is a safe draft correction, the team gets one attempt against the same frozen tests. Review the first failure and the last result.
5. **Decide what to keep.** A feature can be **TESTED** while the review still has gaps. Check requirements no example reached, excluded files, environment assumptions and visual quality. A reviewer can raise a concern even after every measured example passed. Accepting a private project exports the project files without Frostbolt’s private test launcher.

![The generated verification procedure separates four passing examples from a requirement without a direct citation](../docs/images/hermes/evidence.png)

**Read the sentence next to each result.** In the screenshot, all four examples passed. The second sentence still has no direct citation. Open the linked inputs and expected outcomes. If none would catch the wrong behavior, ask for a revision before accepting. Missing coverage stays open even when a related rule passed.

### Check the boundaries

A decimal digit can be lost when JavaScript rounds a large integer. For instance, `9007199254740992 + 1` should produce `9007199254740993`. If a page converts through an ordinary floating-point number first, its label can look plausible and still be wrong. Ask for exact integer arithmetic, give both functions matching signatures and specify how the page must display the result.

For supported plans, Iceblock can check shared examples, opposing branches, boundary values and the displayed digits. Version 1.6.8 can compare a returned JavaScript `BigInt` exactly and retry a rejected integer test proposal before the build. A correct result in Python cannot cover a separate script or its page. Look for an observation from each.

### What happens if the reviewer objects?

If Reviewer A finds a test gap in a new private Autopilot project, Frostbolt can ask for **one revised plan** before building. A new planner and test designer receive the objection. For an eligible unchanged scope, the designer can read the previous proposal and explicitly add just the missing examples. Iceblock checks the original record, validates each new input, rebuilds the procedure and checks that all earlier examples and rules survived. The next reviewer must explicitly resolve the original concern. If the earlier answers were wrong the designer can propose a complete replacement. The old plan stays in the record.

This works within the same unbuilt project. Starting a new project does not transfer tests, previous code or results into it. A stopped or unconfirmed worker cannot supply a partial answer. Check **Activity** to see whether a worker returned and whether Iceblock retained the earlier checks.

### Designing the examples

A separate **Test designer** sees your goal, any clarification, the planned interface, the selected source inventory and the available approved procedures. It can look up files in that inventory. It gets no shell, no permission to edit and no access to other chats. It proposes examples as data, such as an input and the answer you expect. Each designer example cites a phrase from your request. The controller can derive additional checks from explicit requirements and identify the observation it used.

The controller checks the file, action, data types and quoted requirement. It discards conflicting expectations and can request one corrected test list when a proposal is unusable. **Reviewer A** checks whether the examples and expected results make sense before a build. These checks reduce mistakes. A plausible example can still be a poor test, and different workers may use the same model.

| Project | What can run automatically | Where coverage stops |
| --- | --- | --- |
| Static web page or site | Offline Chromium can enter text, press keys, click, select, change viewport size and reload with the same storage. It can check exact text, control state, focus, overflow and item counts. | No live service, remote assets, account login, payment flow or visual quality judgement. Each example begins with a fresh page. |
| Standalone Python, JavaScript or TypeScript | Call a named synchronous function with JSON inputs. For an explicit TypeScript signature using number, boolean and string, also check types in an isolated compiler before transforming the module. | The Python subset and isolated JavaScript engine have limits. Frameworks, imports, ambient dependencies and full application builds need other evidence. |
| Rules and theorems | Generate additional inputs with Hypothesis. Where applicable, compare integer models in Z3 and Lean, or check a standalone Lean file. | Read **Try the proof tools** below for the scope of each result. |
| JSON, JSON Lines, TOML, CSV or TSV | Read a particular value or named table cell. A single field check can cover every JSON edit target. | The example only checks the selected data. Tables use a header row and an exact string comparison. |
| Markdown and plain documents | Check a heading or the presence or absence of exact text. | Writing quality, facts, citations and intent still require review. |
| Larger apps and mixed projects | Index supported files, review changes, check available syntax and structure, exercise supported parts, propose additional project tests and run applicable, previously approved procedures. | A backend, device, compiled app, external dependency or custom test framework may need a separate environment and trusted procedure. |

**Does Iceblock know which test is right?** It can read the available evidence and propose a test. It cannot know an unstated business rule or prove the entire project works. Say what a user should see, what should happen in an edge case, and what must stay unchanged. No test syntax is required. For a membership form, “Reject an empty address and keep the typed name on screen” is enough to guide a useful interaction test.

**See the tests.** Type `Frostbolt: tests` in the project chat. The panel also shows **How Iceblock chose the checks**, the indexed file types and possible tests, results for each case, and **Test files and receipts**. If the plan changes only a script or stylesheet, the designer can look for an HTML page that uses it. Open **Browser loaded** under the result to see which local files the browser requested. A page that misses the entire web edit cannot trigger an automatic correction or verify that change. A loaded file still may contain code the browser never reached.

The generated `iceblock-tests.json` is stored in the private review folder outside the project. It can be replayed with **Retest only**. A revision creates a new suite. It does not add dependencies, rewrite your test files or install a permanent test runner in your repository.

### What happens when a test fails

1. The plugin freezes the reviewed test data before the builder sees them. Iceblock records the baseline, checks a private draft and compares two runs against the same expected answers. Known working and deliberately faulty controls check whether each adapter can tell them apart.
2. If a draft has a reproducible failure, one fresh worker may propose a correction to the approved draft files. It cannot change the frozen tests. An unavailable dependency or uncertain result alone never triggers that repair.
3. The controller runs the checks again. A correction must clear the observed failures and keep the passing examples. A rejected correction stays out of the project. For private work the original draft remains available for QA. An unresolved correction holds an in-place edit before writing.
4. The builder’s saved candidate and independent QA each receive fresh measurements. Frostbolt keeps the earlier failures visible. A passing example establishes that one observation. If more work is needed, revise the goal or request fresh evidence.

### Follow a repair

In this simulated project a score should stay between 0 and 100. The first draft capped high scores but left negative numbers alone. The test for −1 expected 0 and exposed the bug.

| Input | Expected | First draft | Correction | Fresh QA |
| --- | --- | --- | --- | --- |
| −1 | 0 | −1 | 0 | 0 |
| 11 | 11 | 11 | 11 | 11 |
| 100 | 100 | 100 | 100 | 100 |
| 149 | 100 | 100 | 100 | 100 |

The corrected draft kept all three earlier passes and fixed the fourth case. For the final check a separate reviewer received a fresh measurement of the saved candidate. These four cases still say nothing about fractions or missing inputs.

The walkthrough uses fixed worker responses so you can compare each stage. Generated examples may differ from one run to the next.

## Try the proof tools

**You can start in one chat.** The request is the starting point for the checks. Iceblock chooses among the tools that can check it. You don’t need a group chat, a second agent to supervise, or a test setup screen for the built-in checks.

To try the complete path on a new private project, send this in a fresh local chat.

```text
Frostbolt: autopilot python Write clamp_score(score) in main.py. Clamp integer scores to the range 0–100 and preserve every in-range value. Use a standalone function without imports.
```

For a project that is itself a mathematical proof, try this in another new chat.

```text
Frostbolt: autopilot lean Prove a Lean 4 theorem in Proof.lean. Use exactly the statement `theorem add_zero_local (x : Nat) : x + 0 = x`. Use import Std and prove it by rfl.
```

When you know the formal statement, put its exact header between backticks as shown. For one supported standalone declaration, Iceblock can bind the feature to that header and its proof. It compares the normalized statement, checks the proof and audits the reported axioms. A different proposition with the same name fails even if it is provable. For an informal math request, review the theorem it chose. A proof of that theorem alone cannot settle whether the translation captured your intent.

Both are also available as starter prompts in the pane. Select **Private Autopilot**, choose **Try an integer rule** or **Try a Lean proof**, and choose **Start in this chat**. To see the plan first, keep **Plan & build**.

### What did it actually establish?

Open **Evidence → Checks → Properties and proofs**, or type `Frostbolt: proofs` in the same chat. Start with the rule and the input domain. For the score example, −5 and 130 are **valid inputs** even though the result must lie between 0 and 100. A proof about inputs from 0 to 100 alone would miss both boundaries.

| Tool | When Iceblock can use it | What you can inspect |
| --- | --- | --- |
| Hypothesis | A named standalone Python, JavaScript or TypeScript function with a precise supported rule and at least two consistent examples. | The actual generated inputs, edge cases, failures and any earlier counterexample. Passing means **TESTED**. |
| Z3 | A supported Python integer function that can be translated into a mathematical expression. | The translation, the independently proposed rule and any bounds. The solver looks for a disagreement. A reported counterexample must also reproduce on the function. |
| Lean 4 | The same integer model when implementation samples agree, or a standalone theorem file with supported declarations. | The statement, assumptions, reported axioms and, when generated, the proof text. Only the mathematical statement can earn **VERIFIED**. |
| Elan and Lake | Version checks, approved offline builds of supported Lean packages, or a reviewed project procedure. | A toolchain mismatch or unsupported import is shown as a gap. Automatic proof checks do not download dependencies or execute package configuration. |

**A failure that example tests can miss.** Imagine a first draft that returns 42 whenever the score is 73. Tests for negative values and both endpoints will pass. A solver that finds `73` supplies a concrete input to replay against the program.

![The properties panel shows the tested inputs, Z3 result, Lean statement, assumptions and an earlier counterexample](../docs/images/hermes/proofs.png)

*Hypothesis exercised the isolated function on 60 inputs in this illustration. Z3 and Lean compared the translated expression with the rule. A mistake in the translation or a different caller can still matter.*

**If you disagree with the rule**, revise the goal. State which inputs are allowed, the exact result and any exceptions. A new plan gets new checks. **Retest only** reuses the existing plan and records fresh evidence. An unavailable tool, timeout, inconsistent replay or unsupported rule stays inconclusive. A failed proof attempt alone does not establish an implementation bug.

### When the automatic checks fit

- Arithmetic rules support one to four integer inputs, constants, addition, subtraction, multiplication by a constant, min, max, absolute value, local integer updates and simple conditions. The automatic model translator covers a conservative subset of small, standalone Python functions. JavaScript and TypeScript get finite checks because their number semantics differ.
- Other built-in properties cover trimming, case conversion, reversing short strings and sorting short integer lists with duplicates. If no precise supported rule is available, Iceblock can still run ordinary examples.
- A project can contain multiple `.lean` files. The standalone checker handles named theorems with simple declarations, namespaces and `Init` or `Std`. It checks the selected `lean-toolchain` when present. Include that file when narrowing a selection. It rejects placeholders such as `sorry`, extra axioms, custom imports, executable commands and unsupported syntax. Review the reported axioms even when a theorem passes.
- A formula or test proposed by an agent can still misunderstand you. Reviewer A challenges it against your words. Review the statement yourself for high-impact work. No proof result authorizes publication, a custom test or a change to your original folder.

**Check your installation at any time.** Send `Frostbolt: tools` for tool versions and local controls. Send `Frostbolt: bench` for the original Iceblock synthetic benchmark. Both use disposable samples. A good benchmark measures the checker, independently of your project. The benchmark reply includes the command to recheck its saved result.

## Work on a whole project

For an existing project, open **Frostbolt**, choose **Private copy**, then choose the folder. Leave **Whole project** selected. The folder button opens the Hermes folder picker. Frostbolt releases any new Desktop grant after retrieving the path. A prior grant stays in place. You can also paste a path. Use **Review project** if you want a read-only inspection. In chat, replace the example path with the actual folder.

```text
Frostbolt: autopilot Improve empty states throughout the reading list. Keep existing storage and keyboard shortcuts working.
Copy from: ~/Documents/ReadingList
```

Try the [ten-file practice library](guide/practice-library/index.html) first. Its folder sits next to the screenshots in `guide/practice-library`. Open it in a browser to see the starting behavior. For a safe first run, use **Review project → Private copy**, choose that folder and ask the reviewer to check blank titles and duplicate books.

Frostbolt indexes supported source files in subfolders. The Planner can look up the relevant files. Check **Files the builder can change** at plan approval or inspect **Evidence → Plans** after a private run. In **Automation**, search the entire index and see which paths are protected. **Activity** records individual lookups and draft operations. **Evidence** separates files opened by Reviewer B from the project-wide automated checks.

**There is no five-file limit or combined 70 KB limit.** The controller keeps the inventory and file versions. Each worker gets a short brief, can search literal text, page through files and inspect diffs, and only needs to return its own results. A Builder can stage a new file in chunks, make a focused replacement inside a large file or apply one exact replacement to several approved targets. An incomplete turn, an unfinished draft or a missing receipt stops the change. A pattern such as `cards/*.json` or `src/**/*.ts` expands into exact paths before approval. The list stays fixed. A pattern that includes a protected file stops the proposal. If a batch of exact replacements fails halfway, that batch leaves no partial draft. A very large change can pass automated checks while the reviewer has only seen some diffs. The report flags this gap.

Each worker has a 60-minute limit and a finite model context. An automatic source assessment has 110 seconds. Each generated example round has a 90-second budget. The host checks all proposed inputs for conflicts, then keeps up to 32 distinct valid cases. It can add up to eight browser checks from the agreed interactions or expand a small finite table to 64 inputs. A browser case can have up to 18 actions. A separate sealed feature review can take several minutes. A round can pass up to 12 MiB of selected source text to the isolated adapters. A standalone function file can use up to 512 KiB. The project index and source checks are separate from this example budget. A missing runtime, oversized example or unavailable dependency stays visible as a gap. If a check times out, narrow the selected paths and keep the missing coverage visible. Give the team one clear objective at a time. A large index means the worker can find every included file. Check **Evidence** to see how many files it actually read.

### Choose the workspace

- **New project → Multi-file project** lets the team propose a folder structure. Leave the paths blank and state the objective. In **Plan & build**, choose **Use this layout** after reviewing it. In **Private Autopilot**, an unblocked layout can proceed automatically. Frostbolt opens a private working tree in the same chat, with a fresh build plan. Both stages stay in history. You can skip the layout decision by listing the desired paths yourself.
- **Private copy** keeps the original untouched. Supported media such as images, fonts and audio stay with the copy. They never become worker-editable text. **Add new files** can prepare extra relative paths for the plan. Acceptance exports the supported inventory under `~/Frostbolt Projects`. It is a working copy and can omit dependencies and configuration that you will need to run the project.
- **In place** is for a trusted original checkout. Use the exact repository root. **Approving the build permits edits before the final QA decision.** The host checks for drift and preserves a before-image of changes. Already staged files and registered test inputs are protected. A backed-up per-file replacement is used for each change. Stop and uninstall do not revert earlier writes. Keep your own backup. A project-wide procedure runs in the actual checkout and can read more than the files in the worker index.
- **Choose files** narrows access to a comma-separated list of relative names. In a private copy, only those named paths are copied. In-place verification still fingerprints the entire checkout, including ignored entries. Links, nested repositories, unresolved merges, submodules and changing generated files can prevent an in-place run. Use a private copy for complex working trees.

### Start a new project by typing

```text
Frostbolt: autopilot project Build a reading list with a title field and an Add book button. Use separate HTML, CSS and JavaScript files. Start with no books. Clicking the button adds one book. Trim each title. Ignore blank and whitespace-only input. The page must work offline.
```

To supply your own tree, add a line like `Files: README.md, src/main.py, src/storage.py, tests/test_storage.py`. Subfolders are created in the private project. For a website with three known files, use `start site`. For a one-file experiment, choose a web page, Python, JavaScript, TypeScript, Lean 4, Markdown or JSON.

### Scope and exclusions

Choose an owned folder under your home such as `~/Documents/ReadingList`. Whole-project discovery checks nested `.gitignore` patterns. In a Git checkout it also asks Git about exclusions, including parent rules and `.git/info/exclude`, before loading file contents. Use the exact spelling of your folder names. It omits hidden paths, dependency and build folders, linked or special files, common credential names and recognizable key material. A filter cannot recognize every secret. Only share a directory suitable for the local model. Excluded folders count as one skipped entry. A file that falls outside the supported inventory is absent from the private export.

The source reader accepts supported UTF-8 text files up to 4 MiB each. The supported file types include Mermaid diagrams (`.mmd` and `.mermaid`), checksum lists (`.sha256` and `.sha512`) and existing scripts without an extension when they have a recognized interpreter line. The source check reads scripts as text without executing them. Individual media assets can be up to 64 MiB. Inspections and writes require regular owned files. Very large inventories can encounter the coordinator’s per-record size limit, available disk, memory, model context or a worker timeout. A held run cannot certify unseen material.

### Optional chat settings

Put each setting on its own line. Read pasted commands carefully, especially `Workspace:`.

| Setting | Effect |
| --- | --- |
| `Copy from: ~/Documents/ReadingList` | Work in a new private copy. |
| `Workspace: ~/Documents/ReadingList` | Use the trusted original folder. Its registered tests can run with your account permissions. |
| `Files: app.js, index.html` | Limit an existing folder or define a new tree. Omit it to index the whole folder. |
| `Add: src/menu.js, docs/menu.md` | Create these extra paths in a private copy only. |
| `Expect: Add book \| Finished` | Look for the phrases across the chosen edit targets, or all selected files for review. |
| `Expect each: Add book` | Require the phrase in every edit target separately. Useful for a rename. |
| `Handoffs: manual` | Pause between workers. Use with `start`. |
| `Repairs: draft` | Default for automatic builds. Allow one correction before the files are applied. |
| `Repairs: manual` | Skip automatic corrections. Review the evidence and choose a next step yourself. |
| `Repairs: auto` | For an original `Workspace:`, approving the plan also permits one witnessed in-place repair if the draft did not use its correction. |
| `Feature: record` | Narrow Iceblock to an exact approved feature on its original checkout. Omit for discovery. |
| `Testing: source` | With `start`, `qa` or `diagnose`, skip project execution and automatic corrections. Only source and file checks apply. |

## Read the evidence

Open **Evidence → Checks**. The baseline shows the starting version, the builder candidate shows the proposed result, and independent QA measures that version again. A green baseline can mean that a check would pass even without a fix. Read the proposed exception before approving. **Retest only** creates fresh evidence on the same candidate.

### Build confidence in one behavior at a time

Start with an end-to-end outcome. For a handoff queue, that might mean “Save two tasks with the same title, approve the second, reload, and keep the first pending.” The goal can still cover your whole repository. A precise result makes the test plan easier to inspect.

- **Before the build**, think of a shortcut that would appear to work. A queue that keys approvals by title could approve both tasks. Look for a test that distinguishes those outcomes.
- **After the build**, open the test and look at the observed values. Check both tasks before and after the reload. The saved title alone tells you little about approval state.
- **After a repair**, confirm the original failing example still runs. Use **Retest only** to obtain another review of the same files.
- **Before relying on the result**, try one input you kept to yourself. If a wrong result escapes, request a revision that includes that case and a related boundary. For a reusable project, keep important regression tests with the project. The private receipt stays in Frostbolt.

A single model can repeat the same misunderstanding in different roles. Separate workers help you compare their work. An external example, an existing project suite or a proof of a precise rule supplies another way to catch a mistake.

### Follow one example

In an example ten-file project the team changed eight JSON labels from “Borrow” to “Add book” and preserved each numeric ID. A reviewed Python test checked all eight records. Compare these measurements in **Evidence**.

| Stage | Source | Native test | What to conclude |
| --- | --- | --- | --- |
| Baseline | VIOLATION | INCONCLUSIVE | The label was missing. The suite exited with an error. Read the failure before relying on it. |
| Independent QA | TESTED | 8 passed | Every file had the expected label. The suite checked each ID and label together. |
| Retest only | TESTED | 8 passed | Another reviewer received fresh evidence on the same change. No builder ran again. |

**Why this earlier example stayed open.** The example suite measured a data file and had no mapped behavior procedure. Since version 1.5.1, Frostbolt can build a procedure for newly designed checks in a fresh private run. Recorded results stay as they were.

### What runs on its own

**Iceblock runs automatically.** The source probes first exercise known-good and deliberately faulty controls. They read the selected candidate twice in fresh processes, compare the outcomes, and identify reproducible failures. The report names the properties, number of files, results and exclusions. Its digest and the original record are available under the measurement. A missing parser, stale file, interrupted run or failed control cannot produce a passing result for the affected test.

| What is checked | What it demonstrates |
| --- | --- |
| Reviewed words or labels | Expected text appears in the reviewed target scope. HTML checks ignore scripts, styles and common hidden content. |
| Python, JSON, JSON Lines, TOML, XML and property lists | Supported files parse. Python compiles in memory. JSON rejects duplicate keys and nonfinite numbers. |
| HTML and website links | Standalone pages have a title and body text. A new site links its script and stylesheet. Closed web templates check relative file references. |
| JavaScript, JSX, TypeScript, TSX, CSS and Swift | Available, fingerprinted local parsers check syntax. Ordinary inline HTML scripts and styles are included when supported. This does not run the code or type-check the application. |
| Generated examples | The frozen input and expected value are compared against two independent observations. A mismatch or missing dependency remains visible. |
| Feature checks | A generated private procedure or a matching original registration identifies the exact files, checks and controls behind each result. A snapshot is labeled separately. |

A page can contain “Add book” and still do nothing when clicked. **Iceblock source · TESTED** can therefore appear next to **Feature · UNTESTED**. Source checks cannot establish interaction, runtime correctness or a release decision. Automatic examples can execute the selected page or function inside the supported isolated runtime. They never authorize scripts from a project manifest.

| Iceblock result | How to interpret it |
| --- | --- |
| UNTESTED | A matching approved behavior check is missing. A passing source check can coexist with this result. |
| INCONCLUSIVE | A control, environment or evidence problem prevents a reliable decision. |
| VIOLATION | A named failing input was reproduced. Inspect the expectation and actual result. |
| TESTED | The reviewed examples and required controls passed for the identified version. Other cases can still fail. |
| VERIFIED | The named theorem or integer model was proved under its stated assumptions. The full project does not inherit that label. |

**Accept with gaps** records your acknowledgement of open coverage or findings for that exact candidate. It can preserve a known failure. It does not turn the result green. **Authorize one repair** requires a specific Iceblock failure and an explicit decision. With `Repairs: auto` an unused attempt may be delegated when the in-place plan is approved. A different reviewer retests the repair. Earlier failures stay visible. A failed source check alone grants no edit permission.

### How runtime automation works

On a trusted original checkout, leave **Limit to one approved Iceblock feature** empty to discover all matching registrations. The plugin checks the exact project identity, covered source paths, reviewed inputs and executable bindings. It preserves registered checks and their references as protected files. For an approved change, it records a baseline, then runs fresh procedures during independent QA. Approved repairs and explicit retests get new receipts. Multiple receipts stay separate. A failing example cannot be hidden by another feature passing.

An approved example set can run even if the full native procedure is missing. Its example result is shown separately. A registered native-only suite can run on its own whole checkout. The broader feature stays open until the required coverage exists. A selected feature only counts as the whole goal if its reviewed behavior matches the exact goal, including capitalization, and covers the selected scope. A clarification or a broader goal keeps the remaining work open. Selecting an ID does not extend that coverage.

**To skip runtime execution**, choose **Plan & build** and clear **Run isolated examples** in **Checks and handoffs**. For an original checkout, clear **Run matching reviewed tests and isolated examples**. The equivalent chat option is `Testing: source`. Existing protected files stay protected. A stale registration can prevent safe in-place edits until its inputs are reviewed. Use a private copy to continue without that registration.

## Optional recurring tests

**Most projects can skip this section.** This is the separate workflow for permanently approving a specific project script in a trusted original checkout. Use the automatic test setup above for one project revision.

**You can add a native test without leaving Hermes.** A native test is a program in your project that checks how the software behaves. Frostbolt can run an approved program on later handoffs. Programs run with your account permissions and can load changed application code. A disposable home and short timeout are not a security sandbox. Only enable code you trust.

1. Choose **In place**, select the exact trusted folder and open **Advanced · register a recurring project test**. Use **Find test files in chat** for suggestions based on filenames. This step runs no tests. If Hermes creates a new chat from a draft, reselect the folder if needed.
2. For a practice run, copy the entire **practice-library** folder into Documents. Choose that copy. Use `book-labels` as the test ID, `tests/test_books.cjs` as the entry, **JSON counts** as the report, `6` as the minimum and `docs/requirements.md` as the other protected file. The [test script](guide/practice-library/tests/test_books.cjs) checks the [list logic](guide/practice-library/src/library.js). The [interaction checklist](guide/practice-library/docs/checks.md) covers browser behavior separately.
3. Choose **Preview test**. The test is inactive. Check the script, dependencies, exact folder, arguments, thresholds and protected inputs with an independent reviewer. Every file that must remain fixed should be included. Leave the implementation being tested out of the protected list.
4. After review, enter the independently checked fingerprint and the reviewer’s actual identity. Confirm the authorization and choose **Enable reviewed test**. The name is self-reported. Frostbolt verifies the fingerprint, chat and folder identity. It cannot verify a person’s identity. **Discard test preview** cancels a pending preview. Enabling a test never starts it.
5. Start **Review project → In place → Whole project** against the same folder with matching tests enabled. Ask it to check blank titles and duplicate copies. In **Evidence**, the practice suite should show **6 passed**. The broader feature can remain **UNTESTED**. Choose **Retest only** to collect new evidence, or **Stop** to finish without a build.

**Supported scripts** use the kit’s isolated Python with `-IB` or a local Node executable. A Python script can produce a standard unittest summary. Python and Node can both return one JSON object containing integer `passed`, `failed` and `skipped` counts on standard output, with no error output. The default is 60 seconds with no extra arguments or skips. The timeout can range from 1 to 600 seconds. It does not invoke npm scripts or set up a separate project environment. A missing runtime or a changed test cannot earn a passing receipt. The form adds new procedures only. Use the advanced Iceblock workflow to review a higher version of an existing procedure.

### Additional tools for a reviewed test

In **Advanced · register a recurring project test → Additional tools and runner**, enter only what an existing test needs. For example, `lean, lake, z3` supplies `FROSTBOLT_LEAN`, `FROSTBOLT_LAKE` and `FROSTBOLT_Z3` as absolute paths. The Python runner can also import the checked Hypothesis and Z3 libraries. Use **Executable script** only for a trusted executable Python, JavaScript or shell entry that emits the same JSON counts. Open the preview to check the exact launch arguments, tool paths, hashes and protected files. No program runs during preview.

| If the project needs | Tool names you can request |
| --- | --- |
| Standalone or package-level proof tooling | `lean`, `lake`, `elan`, `z3` |
| Browser or JavaScript tooling | `node`, `playwright`, `chromium` |
| Swift or Xcode builds and results | `swift`, `swift-test`, `xcodebuild`, `xcresulttool` |
| Diagnosis or profiling for a trusted test build | `lldb`, `xctrace` |

For Swift, choose **Find Apple targets** or send `Frostbolt: apple ~/Documents/MyApp`. It looks for supported Apple containers at the top level. For a nested package add `Container: App/Package.swift` on a second line. This read-only probe cannot choose a scheme or run a test. The bundled [Xcode adapter](../iceblock/adapters/xcode/prepare.py) supports reviewed XCTest and Swift Testing procedures with result bundles. A Swift syntax pass is separate from an actual test run.

A change to a selected tool, protected script or registered input can make the registration stale. The checked paths help existing tests find their tools. They do not limit what an authorized native program can access as your account. Never authorize unknown code.

**For a direct feature decision in your original checkout**, Iceblock also needs a requirement, expected examples, a reviewed adapter, passing and failing controls and a reviewed native test command. The automatic private-run policy covers only Frostbolt’s built-in adapters on a private project. An existing checkout or project script needs its own permission. No approval transfers from a different location.

The [Iceblock guide](../iceblock/README.md) and [procedure reference](../iceblock/WORKFLOW.md) describe advanced setup. The package contains both under `frostbolt/engine/iceblock/`. Those documents use Codex paths. The Hermes kit lives at `~/.hermes/plugin-data/frostbolt/kit/iceblock`.

## Chat shortcuts

| Send in your local chat | What happens |
| --- | --- |
| `Frostbolt: autopilot python Make a clamp_score function that keeps scores between 0 and 100` | Delegate a private build and automatic checks in one message. |
| `Frostbolt: qa ~/Documents/practice-library` | Review a private copy and ask in this chat if extra checks need permission. |
| `Frostbolt: setup` | See the selected checks, approved scopes, project reports and remaining gaps. |
| `Frostbolt: tests` | Inspect the current examples, expected answers, observations and frozen test file. |
| `Frostbolt: procedure` | See the verification steps, linked requirements, coverage limits and current Iceblock receipt. |
| `Frostbolt: tools` | Check the private kit, proof controls, original browser driver and Apple tool availability. |
| `Frostbolt: proofs` | See the rule, model, counterexample, checked statements and assumptions for this project. |
| `Frostbolt: bench` | Run the original synthetic checker benchmark and get its replay command. |
| `Frostbolt: apple ~/Documents/MyApp` | Find supported Apple containers without building or granting permission. |
| `Frostbolt: status` | See where you are and the available commands. |
| `Frostbolt: plan web Design a reading list` | Plan and review only. |
| `Frostbolt: start site Create a three-file portfolio` | Prepare index.html, styles.css and app.js. |
| `Frostbolt: start document Draft a short welcome guide` | Prepare README.md. Use `python` for main.py or `json` for data.json. |
| `Frostbolt: guided Make a booking form` | Clarify consequential requirements during planning. |
| `Frostbolt: handoff` | Prepare a continuation at an eligible pause or decision. Nothing moves automatically. |
| `Frostbolt: demo` | Run the disposable CSV failure example with simulated workers. |
| `Frostbolt: demo repair` | Run a separate practice repair and retest. It cannot change a live project. |

The pane handles decision codes for you. If you prefer typing, use the exact command shown by the latest `Frostbolt: status`. An old approval, a quoted message, a mere “yes” or a worker reply cannot stand in for the current owner decision.

## Leave, return or move

Close the expanded view with **Back to chat**. To resume later, reopen the same conversation and send `Frostbolt: status`. Your project history lives with its chat. On a closed project, select **New project** or start a new chat. The history selector appears after you have more than one project in a chat.

You can choose **Automation → Continue in a fresh chat → Prepare continuation** at a supported planning pause or decision. Copy the generated line into a new, unused default Hermes chat. The coordinator rechecks the checkpoint and evidence and issues a new writer. The project moves only when the receiving request succeeds. The old decision expires. Completed QA is shown again without being repeated. Resolve a live assignment, hold or owner edit in the original chat.

| If you see… | What to do |
| --- | --- |
| No pane | Check **Hermes Market → Plugins → Installed → Frostbolt** in the main inventory. Open the right panel and select Frostbolt. Choose a new chat with the local default Hermes agent. |
| Disconnected or old controls | Once the current turn is idle, send `Frostbolt: refresh panel`. If needed, reopen Desktop after other jobs finish. Run **Check Frostbolt.command** to verify the two copies. |
| Provider temporarily unavailable | Hermes can retry if the requested model is loading or there is too little free model memory. Check the active model in oMLX. If needed, choose a loaded local model in a fresh Hermes chat after the original run stops. Frostbolt never changes your model or memory settings. |
| Local model required | Select the local oMLX chat-completions model. Check that any delegation override also points to a loopback address. |
| Worker stopped or output held | Read **Activity**. If offered, revise or stop. The plugin refuses shortened assignments, incomplete answers, unavailable tools and unconfirmed steering. |
| Interrupted | Let the original worker stop. If the host is stuck, close that host after safeguarding other work. Choose **Check recovery** or use the exact recovery command from status. The plugin reconciles the recorded boundary before allowing further work. |
| Source changed | Inspect the outside change. Finder metadata, a background tool or a project edit can change a measured folder. Request a fresh review or revision once it is stable. |
| Runtime changed | Let any Hermes update finish and run **Check Frostbolt.command**. The affected adapter may need a compatible version. Start a fresh review with a stable runtime. |
| A page never loaded the edited script | Check the page name and its script link. Try a revision naming the page and action you want tested. An unrelated page cannot verify that edit. |
| Example checks pass but the feature or review stays open | Read **Coverage gaps** and check the requirement beside each case. Revise with a missing rule or edge case. Only accept with gaps if you understand what is still open. |
| Another project is busy | Return to its chat and let it reach a decision or stop. One worker is allowed across this kit. |

## Installation and removal

The example adapters check the local Python, JavaScript engine, Chromium and driver identities before executing code. An upgrade can make a particular adapter unavailable. Check **Coverage gaps** after a Hermes update. A missing runtime never counts as a passing behavior test.

The target is a managed Hermes installation on an Apple Silicon Mac with CPython 3.14, Git, the native agent lifecycle, Desktop SDK and a loopback chat-completions model. Hermes, the model, Xcode, Lean, Z3 and browser runtimes are separate local installations. A missing or updated tool can leave a coverage gap.

**To install the release**, extract the whole folder and keep it together. Open **Install Frostbolt.command**. If prompted by Hermes, enable Frostbolt in the main plugin inventory. Start a fresh default local chat. **Check Frostbolt.command** verifies both managed copies and runs nine example checks plus Hypothesis, Z3 and Lean controls with built-in samples, including a button click in a temporary offline browser. It reads local worker status and runs the samples without opening project files, starting a model or registering a test. You can run it after a Hermes update. It is optional. The installer refuses unrelated or modified files with the same name.

**To uninstall**, finish or stop active workers, then open **Uninstall Frostbolt.command** in this folder. Restart Hermes when convenient to unload any already running copy. Removal is scoped to the verified Frostbolt plugin, its managed Desktop copy and its own selection. The script keeps the private toolkit if there is pending work, a custom setup or changed data. It refuses removal if it cannot verify a worker stopped.

| Location | What remains |
| --- | --- |
| `~/.hermes/plugins/frostbolt` | The installed backend and bundled panel. Removed by the uninstaller. |
| `~/.hermes/desktop-plugins/frostbolt` | Hermes’ managed panel copy. Removed with the package. |
| `~/.hermes/plugin-data/frostbolt` | Local project history, private snapshots, receipts, approved package downloads, test previews, reviewed registrations and coordinator records. Kept to protect your work. |
| `~/Frostbolt Projects` | Accepted new or copied projects. Kept. In-place edits stay in their original folder. |
| Hermes conversations and preferences | Chat messages and Desktop’s previous plugin choice can remain after removal. |

Keep the retained folder private. It can contain source copies, coordinator records and verification data. The plugin adds no login items, scheduled tasks, independent daemons or Hermes source patches.

See [compatibility and testing](Compatibility.md) for the tested environment and evidence limits.
