# Frostbolt for Hermes distribution notices

The plugin includes source from Frostbolt 0.6.0. Its [third-party notices](https://github.com/pastashrimps/frostbolt/blob/v0.6.0/THIRD_PARTY_NOTICES.md) and [guide license](https://github.com/pastashrimps/frostbolt/blob/v0.6.0/docs/MATT-POCOCK-LICENSE.txt) remain under `frostbolt/engine/` in the ZIP. Third-party licenses apply to their respective components. No project-wide license is granted for the remaining original material.

The installable archive also contains these components.

- Lucide icon data with its [original license](frostbolt/desktop/Lucide-license.txt). The Frostbolt symbol is drawn in the plugin.
- Hypothesis 6.177.1 for CPython 3.14 on macOS arm64 and sortedcontainers 2.4.0 as pinned Python wheels under `frostbolt/wheels/`. The license files remain inside the wheels under the corresponding `.dist-info` folders. They are extracted with the private environment.
- The private `frostbolt/qa-pytest.zip` contains pytest 9.1.1, iniconfig 2.3.1, packaging 26.4, pluggy 1.7.0 and Pygments 2.21.1. Each distribution’s license and metadata remain in its `.dist-info` folder in the archive. The test driver checks the archive fingerprint before using a temporary copy.
- Compiled panel code and editable source. Hermes provides the plugin SDK, React and the model connection. The package contains no model weights, account credentials or Hermes application.

For static checks, the adapter can use locally installed esbuild and Swift parser binaries whose file fingerprints match the tested versions. The adapter supplies source text on standard input. The example test suite uses Node’s built-in assertion module. These executables are not redistributed by this package.

Generated examples use the existing managed CPython 3.14 interpreter, QuickJS native extension, esbuild, Node, Playwright Core and Chromium for Testing where available. These runtimes are checked against the tested local binaries and are not redistributed here. Browser tests use separate temporary contexts. Function tests use fresh child processes and the macOS sandbox. The generated cases and observations are private review data.

Generated procedures include only the fixed plugin adapters, owner-supplied requirements and normalized test data. They are registered under the built-in private-run policy. This policy applies only to these local runs and grants no permission to execute an arbitrary project script. Exact TypeScript function checks can use the already installed, fingerprinted TypeScript 6.0.3 compiler and standard declarations with local Node. The compiler and its declaration files remain in Hermes.

For proof checks the adapter can use the owner's installed Lean, Lake, Elan and Z3 tools. The release includes a small loader that verifies the installed Z3 binding sources and native library before importing them into the private Python environment. No solver binaries, external binding sources, Lean libraries, Apple developer tools, private proof files, existing approvals or credentials are distributed in this package. The third-party tools retain their own licenses. Removing the plugin does not remove those system tools.

The install receipt covers the plugin files. The accompanying ZIP checksum covers the complete release archive, including the local setup scripts, guide and tests. Neither file authenticates an unknown distributor. Do not import an unknown replacement or copy existing approvals from another kit.
