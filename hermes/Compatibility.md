# Compatibility and verification

**Frostbolt for Hermes 1.6.8** packages the [Frostbolt 0.6.0 engine](https://github.com/pastashrimps/frostbolt/releases/tag/v0.6.0) with a Hermes backend and Desktop panel. Treat this as an experimental local plugin. It uses host APIs that can change between Hermes builds.

## Check your setup

| Component | Requirement and limits |
| --- | --- |
| System | Apple Silicon macOS with Git, `/usr/bin/python3` and the macOS sandbox. The Hypothesis wheel targets CPython 3.14 on arm64. Other operating systems and CPU architectures are untested. |
| Host | The default managed Hermes profile under `~/.hermes`. Launch Hermes once to initialize it. The manifest declares Hermes ≥1.1.2. The installer also checks the plugin, lifecycle and file discovery APIs. A version number alone cannot ensure compatibility. |
| Model | A working local chat-completions endpoint with tool calls. The bridge requires a loopback URL for the chat and checks the delegated worker too. Use the default profile on **This device**. A local URL cannot establish how an independently configured server handles its data. |
| Interface | The Desktop panel uses the Hermes plugin SDK. Chat controls also work in supported terminal sessions. Remote profiles, alternate homes and shared servers are outside this release’s test coverage. |
| Verification | The package includes two Python wheels and a private pytest bundle. Browser, JavaScript, TypeScript, Lean, Z3 and Apple checks depend on available, compatible local tools. Some adapters check exact binary fingerprints. A new version may require a plugin update. |

The release check environment was macOS 27.2.1 arm64, CPython 3.14.9 and Hermes agent revision `953163d0e1`. The plugin does not install Hermes, a model server, developer tools or system packages. Read [the component notices](NOTICE.md) for the full split.

## Before trusting a result

1. **Check Frostbolt.command** checks the installed copies and exercises local adapters with built-in samples. A missing adapter can leave installation intact and its test inconclusive.
2. Use `Frostbolt: tools` to check availability. Open `Frostbolt: procedure` during a project to see which checks apply. The procedure can be partial.
3. Review each expected and observed value. In a reading list, an Add book label can pass a source check while its click handler does nothing. Ask for a click and a visible change in the list.
4. Look for uncovered requirements and skipped files. A passing example covers that input. A solver or Lean result applies to the displayed rule, domain and assumptions. It cannot establish correctness for the entire app.

## What the release checks exercise

- **Installation and recovery.** Disposable profiles exercise installation, verification, updates, ownership conflicts, worker locks, removal and retained data.
- **Coordination.** Offline fixture workers use the real Hermes lifecycle to exercise handoffs, steering, stopping, approval decisions, multi-file edits and fresh QA. UI screenshots use the built panel with a simulated host.
- **Project and verification boundaries.** The suite covers the 1,024-file edit fixture, exclusions, frozen expectations, replays, weak checks, mismatched evidence and proof controls. The integer regressions exercise precision loss, exact JavaScript `BigInt` results and rejection of invalid examples.
- **Limits.** Fixture tests check orchestration and adapters. They do not measure the judgment of a live model. A model can misunderstand the same request in multiple roles. The 1.6.8 release checks do not demonstrate an unattended live-model build of a complete application. Review the scope, tests and diff before acceptance.

See [build and test instructions](https://github.com/pastashrimps/frostbolt/blob/hermes-v1.6.8/hermes/BUILD.md) for reproduction. The release includes the synthetic fixtures. Personal projects, chat transcripts, approval records, run databases and test receipts are excluded.

## Execution and data

Use a private copy of a folder you are comfortable sharing with your model. The inventory filters common secret names and unsupported files, but it cannot identify every sensitive value. Inspect exclusions. A private export can omit excluded assets.

A request for extra project tests, a dependency download or a trusted Mac build specifies what you would authorize. Downloads can disclose package names to public registries. A trusted Swift or Xcode build may execute project code with your account’s permissions and network access. Only approve code you trust. Declining optional execution leaves the gap visible.

**In place** can write to the original checkout and reuse registered tests. Removing the plugin leaves those edits and your private history intact. [Read the file and removal details](GUIDE.md#installation-and-removal).
