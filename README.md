![Frostbolt](docs/images/frostbolt.png)

**Frostbolt gives you a second opinion before the first edit and a fresh review after the last one.** Describe a change in one chat. A planner proposes the work, a builder implements it, and an independent reviewer shows what passed, what failed and what’s still unknown. You decide what ships.

| Choose your host | Download | Start here |
| --- | --- | --- |
| **Hermes Desktop** · Apple Silicon Mac | [Plugin 1.6.8](https://github.com/pastashrimps/frostbolt/releases/tag/hermes-v1.6.8) · [ZIP](https://github.com/pastashrimps/frostbolt/releases/download/hermes-v1.6.8/frostbolt-hermes-1.6.8.zip) | [Install and see the panel](hermes/) · [One-chat walkthrough](hermes/GUIDE.md) |
| **Codex** · local skills and CLI | [Frostbolt 0.6.0](https://github.com/pastashrimps/frostbolt/releases/tag/v0.6.0) · [ZIP](https://github.com/pastashrimps/frostbolt/releases/download/v0.6.0/frostbolt-0.6.0.zip) | [Getting started](docs/GETTING_STARTED.md) · [Follow a handoff](https://frostbolt-supervised.ripplingberry64.chatgpt.site/#home/handoffs) · [Documentation](docs/) |

**Using Hermes?** The [standalone plugin](hermes/) includes the 0.6.0 engine, Iceblock and six role guides. You can watch handoffs, steer a worker and check the evidence in the Desktop panel. Use the plugin ZIP for Hermes. The installation prompt below is for Codex.

## Why one fresh agent at a time?

| What can go wrong | How Frostbolt handles it |
| --- | --- |
| Old guesses creep back into a long chat. | **Fresh context.** Each worker gets one assignment, a short brief and the relevant files. You can move coordination to a fresh chat between phases. |
| Agents burn tokens on the same task in parallel. | **One active worker.** Each assignment closes before the next starts. Workers load only the guide they need. You can ask for just a plan or just QA. |
| Tests pass for the wrong reason. | **Independent reviews.** Reviewer A looks for a broken solution that would pass the proposed tests. Reviewer B checks the result without seeing the builder’s verdict. |
| A passing result belongs to yesterday’s code. | **Evidence tied to the change.** Frostbolt checks the checkout and revision. Iceblock flags missing or stale evidence before you decide. |

**Need a fresh chat?** Ask “Prepare a continuation for a fresh chat.” When the worker has stopped and the evidence still matches, copy the [continuation prompt](frostbolt/README.md#continue-in-another-chat) into a new chat in the same checkout. Your pending decision stays open. Nothing runs in the background.

## Give this prompt to your agent

Copy this into a new Codex chat. If you already have the release, open the extracted folder first. Your agent should show you the install locations and wait for approval.

```text
Set up Frostbolt 0.6.0 on this Mac. Use my trusted source folder
or get v0.6.0 from pastashrimps/frostbolt on GitHub. Check the ZIP
against the release checksum before extracting it.

Read docs/GETTING_STARTED.md. Inspect the installer, Git, Python
and the source manifest. Preview the install. Stop on conflicts
or mismatches. Show me the plan and wait for approval.

After approval, install the stack and pinned packages. Verify
the version, six skill links and both disposable CSV demos.
Explain the failure and retest. Leave my projects untouched.
```

**You’ll need** a Mac, Git, Python 3.11 or newer, and Codex with local skills and separate agents. [Setup guide](docs/GETTING_STARTED.md) · [Optional tools](docs/TOOLS.md)

**Try it on your project.** Open the project in a fresh Codex chat, select **/frostbolt** and adapt this request.

> Use this chat only. Review saving an edit and reopening it. Have a fresh reviewer check what should happen, run the relevant trusted tests and show me what remains untested. Stop before changing files.

## What a passing test can miss

The demo’s CSV reader passes both built-in tests. Then Iceblock tries `"a,b",c`. A spreadsheet should show two columns. The reader produces three, and a second run reproduces the error.

![The broken reader splits a quoted comma into three fields. After one repair it keeps “a,b” together and “c” separate.](docs/images/quoted-comma.png)

The first run stops at **VIOLATION**. In a separate exercise, one repair passes all five examples twice and earns **TESTED**. Both exercises run real checks with simulated assignments in temporary folders. More inputs could still fail.

[Try the QA lab](https://frostbolt-supervised.ripplingberry64.chatgpt.site/#lab) · [Inspect the demo](frostbolt/lib/demo.py) · [How Iceblock checks a result](iceblock/README.md#how-a-check-earns-its-result)

<details>
<summary>How to read all five QA outcomes</summary>

| Outcome | What you know | What to ask next |
| --- | --- | --- |
| **TESTED** | The named examples passed. | Which boundary is still missing? |
| **VERIFIED** | A proof holds in the stated model. | Do its assumptions match the code? |
| **VIOLATION** | A valid input broke the rule again on replay. | Can I see the expected and actual results? |
| **INCONCLUSIVE** | A tool, control or evidence problem blocks a decision. | What would make this check reliable? |
| **UNTESTED** | The behavior lacks a check. | What is the smallest useful test? |

</details>

## Where you decide

Review the plan before the builder starts. After QA, you can accept the change, request more evidence or stop. A failed check never authorizes an edit.

```mermaid
flowchart TB
    accTitle: One worker at a time, two decisions for you
    accDescr: Frostbolt scopes the goal. A researcher proposes a plan. Reviewer A challenges it. Revise or approve. A builder tests and edits. Reviewer B runs Iceblock and reports the evidence. You can request diagnosis, approve one repair with fresh QA, or stop. Release stays on hold.
    subgraph Plan["01 · Design review"]
        direction LR
        C["Frostbolt<br/>Set scope"] --> R["Researcher<br/>Draft a plan"] --> A["Reviewer A<br/>Find gaps"]
    end
    Plan --> Go(["Your plan decision"])
    Go -. Revise .-> Plan
    Go -->|Approve| Work
    subgraph Work["02 · Build and verify"]
        direction LR
        D["Builder<br/>Test and edit"] --> B["Reviewer B<br/>Run Iceblock"] --> E["Evidence<br/>and gaps"]
    end
    Work --> Q(["Your QA decision"])
    Q --> Why["Diagnose<br/>Report only"]
    Why -.-> Q
    Q --> Fix["Approve fix<br/>Fresh retest"]
    Fix -.-> Q
    Q --> Hold["Accept or stop<br/>Hold release"]
    classDef agent font-size:18px,fill:#10233d,stroke:#6ba7e6,color:#eef6ff
    classDef review font-size:18px,fill:#07374a,stroke:#51d6e8,color:#ceffff,stroke-width:2px
    classDef owner font-size:18px,fill:#c0eaff,stroke:#1684cc,color:#052139,stroke-width:2px
    class C,R,D,E,Why,Fix,Hold agent
    class A,B review
    class Go,Q owner
    style Plan fill:#081727,stroke:#355675,color:#aedcff
    style Work fill:#081727,stroke:#355675,color:#aedcff
    linkStyle 0,1,5,6 stroke:#88d1ff,stroke-width:2px
```

You can also request a **retest without edits**. An approved repair covers one fix and one fresh review. If that fails, you see both results. Release always needs a separate decision.

[Trace the full loop](https://frostbolt-supervised.ripplingberry64.chatgpt.site/#map) · [Explore every branch](docs/WORKFLOW.md) · [See what the coordinator enforces](frostbolt/README.md)

## Six skills, loaded when needed

| When you want to… | Use |
| --- | --- |
| Coordinate a change from plan through review | [Frostbolt](skills/frostbolt/SKILL.md) |
| Pick up an unfamiliar project or resume after a break | [Altertime](skills/altertime/SKILL.md) |
| Resolve a requirement that could change the design | [Grill with Docs](skills/grill-with-docs/SKILL.md) |
| Start an approved change with a failing test | [TDD](skills/tdd/SKILL.md) |
| Check one behavior against an independent expectation | [Iceblock](skills/iceblock/SKILL.md) |
| Investigate a failure and report back before fixing it | [Diagnosing Bugs](skills/diagnosing-bugs/SKILL.md) |

Frostbolt chooses the relevant skill during an active session. Otherwise you call each skill explicitly. [See sample requests](skills/README.md).

### What we measured

A [paired test](docs/VALIDATION.md) ran four sample programs with clean and misleading context. All 36 decisions matched the expected outcomes, including 16 that correctly left gaps open. The test exercised the verification rules without live agents. It did not measure billed tokens.

[Documentation](docs/README.md) · [Evidence rules](iceblock/WORKFLOW.md) · [Xcode example](docs/XCODE.md) · [Test suite](scripts/check.py) · [Code map and contributing](CONTRIBUTING.md#find-the-change)

Original work remains unlicensed. [Third-party notices](THIRD_PARTY_NOTICES.md) cover the adapted material.
