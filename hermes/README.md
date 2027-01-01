# Frostbolt for Hermes

Give a local Hermes chat a project. Watch a planner, test designer, builder and independent reviewers take turns. Send a note while a worker is active, inspect a failing example and decide whether to keep the result.

**[Download 1.6.8 for Apple Silicon](https://github.com/pastashrimps/frostbolt/releases/download/hermes-v1.6.8/frostbolt-hermes-1.6.8.zip)** · [Checksum](https://github.com/pastashrimps/frostbolt/releases/download/hermes-v1.6.8/SHA256SUMS) · [Beginner’s guide](GUIDE.md) · [Compatibility](Compatibility.md) · [Build from source](https://github.com/pastashrimps/frostbolt/blob/hermes-v1.6.8/hermes/BUILD.md)

![Frostbolt run map paused for approval. Reviewer A asks how to handle duplicate book titles.](../docs/images/hermes/run-map.png)

*The panel is running with sample project data. Here the plan checks for an Add book label. The reviewer wants to know what happens if two books share a title.*

## Install once

Use a Mac with Apple Silicon, a managed Hermes Desktop installation with CPython 3.14 and the native agent tools, Git, `/usr/bin/python3` and a working local chat-completions model. The tested setup uses the default local profile and oMLX. [Check the requirements](Compatibility.md) before running an installer. Hermes, model weights and optional system tools are separate downloads.

1. Download the **plugin ZIP** and **SHA256SUMS** above into the same folder. In Terminal, run `shasum -a 256 -c SHA256SUMS` there. Continue only if the ZIP returns `OK` and you trust its source.
2. Unzip the archive. Keep **Frostbolt-Hermes** together. Open **Start Here.html** for the offline walkthrough. The GitHub source archives contain development files and require a build.
3. Launch Hermes once and let active jobs finish. Open **Install Frostbolt.command**. Check **Hermes Market → Plugins → Installed → Frostbolt**. Enable it if prompted and reopen Desktop when idle.
4. Run **Check Frostbolt.command** to verify the plugin and see which tools work on your Mac. A changed runtime can make a specific check unavailable.

## Try one chat

Open a new chat on **Hermes · This device**, select your local model and send this message.

```text
Frostbolt: start web Build a reading list. Trim titles and ignore blank input. If two books share a title, finishing one must leave the other unread.
```

**Plan & build** waits for you to approve the plan. For a new private project, replace `start` with `autopilot` to let a clear review advance to the build. Both modes keep the final decision with you. No group chat or schedule is needed.

| While it runs | Where to look |
| --- | --- |
| Follow the work | Open the **Frostbolt** pane and select **Run map**. Select a stage to inspect the assignment. |
| Steer the current worker | Send a note while **Steer this worker** is open. **More time** extends this window. **Pause after this worker** holds the next handoff. |
| Check the result | Open **Evidence** or send `Frostbolt: procedure`. Look for a case that actually adds both books and finishes one. A page can show the right label and still have a broken button. |
| Make a decision | Review the diff, expected and observed values, and gaps. Retest, revise, stop or accept the private copy. |

## What Iceblock measures

For supported private projects Iceblock prepares examples before coding, runs checks on isolated drafts and can request one correction. You can inspect the original failure and the fresh QA result. Extra execution, package downloads and trusted Mac builds have distinct approval rules.

![One requirement has four tested cases and a verified rule. The second requirement lacks a direct citation.](../docs/images/hermes/evidence.png)

*These four cases passed. The second requirement still needs attention.* [See what a proof establishes](GUIDE.md#try-the-proof-tools) or [practice on a ten-file project](guide/practice-library/README.md).

## Where your files go

A new project starts under `~/.hermes/plugin-data/frostbolt/runs/`. Accepting a private project exports its files to `~/Frostbolt Projects`. Private test data and receipts stay in Hermes. **In place** can modify your original checkout. Choose **Private copy** for a first run.

To remove the plugin, finish or stop active workers, open **Uninstall Frostbolt.command** and reopen Hermes. The uninstaller checks ownership before removing the backend and Desktop panel. It preserves private run history, approved test data, exports, original project files and chats. See [installation and removal](GUIDE.md#installation-and-removal) and [third-party notices](NOTICE.md).
