"""Fixed verification tools for this installation. A project cannot supply a tool path."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import pwd
import shlex
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TOOLCHAIN = "leanprover/lean4:v4.37.1"
# Resolve the account's installed tools, never an imported project, user-supplied
# path, ELAN_HOME, .lake, PATH entry or temporary HOME from a review process.
ACCOUNT = Path(pwd.getpwuid(os.getuid()).pw_dir)
LEANROOT = ACCOUNT / ".elan/toolchains/leanprover--lean4---v4.37.1"
HERMES = ACCOUNT / ".hermes"
NODE = HERMES / "tools/node-26.15.1-darwin-arm64/bin/node"
MODULES = HERMES / "hermes-agent/node_modules/.pnpm"
DRIVER = MODULES / "playwright@1.65.0/node_modules/playwright"
CORE = MODULES / "playwright-core@1.65.0/node_modules/playwright-core"
BROWSER = HERMES / "tools/chromium-1254/chrome-mac-arm64/Google Chrome for Testing.app"
Z3 = Path("/opt/homebrew/Cellar/z3/5.4.1/bin/z3")
ELAN = Path("/opt/homebrew/Cellar/elan-init/4.5.0/bin/elan")
PINS = {
    "lean": "c7da4c1b7adf0834e19aff92bf06da80172405a93f54964b4abbe820366a96de",
    "lake": "a623e36bff59ad0b3df78fbce7bb282176e91fd0d6df6de75b8dd4b83caf9d3c",
    "elan": "459868136921430f917651af50f5342b4725adae1c59f0b8e74b98ab8545425b",
    "shared": "584ea9c9a87dc259d5833e94bd2a4ecdda77b5a8ba983df2ccbe20a5477ea300",
    "modules": "c8ef2953d73a48190737331cf69e2c51752ec9390c4598d76b39c1386879d1d9",
    "z3": "d718e4244d2a10b2c57b551f92b7396531b4564f09280067e2635afd78f0806f",
    "node": "7bc30ef77e903a8c55b5a37593066215598f18069d0f054d4b90db5011749470",
    "driver": "3b3c99f998fe522bc0701d98e741aa6ddde27dc1b515274d7332e8e82b42f90d",
    "core": "21416ac9bdf5a24d808ed3873bfd82d95ae7654f755c615486cfff8bbbc7b130",
    "browser": "c367e670323674472f08bee319b0347d4c5babe56496d7bfc50fa98408a21d62",
}

class Unavailable(ValueError):
    """No evidence in this channel. Never turn infrastructure failure into a defect."""


def need(ok, message):
    if not ok:
        raise Unavailable(message)


def filehash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def tree(root, paths=None):
    need(root.resolve(strict=True) == root, "The pinned component moved.")
    h = hashlib.sha256()
    for path in sorted(paths if paths is not None else root.rglob("*")):
        if path.is_symlink():
            need(path.resolve(strict=True).is_relative_to(root), "An external runtime link changed.")
        elif path.name != ".DS_Store" and path.is_file():
            h.update(path.relative_to(root).as_posix().encode() + b"\0" + bytes.fromhex(filehash(path)))
    return h.hexdigest()


def checked(name):
    path = {"lean": LEANROOT / "bin/lean", "lake": LEANROOT / "bin/lake",
            "elan": ELAN, "node": NODE, "z3": Z3}[name]
    resolved = ELAN.with_name("elan-init") if name=="elan" else path
    need(path.resolve(strict=True) == resolved and filehash(path) == PINS[name]
         and os.access(path, os.X_OK), "The installed " + name + " executable changed.")
    return path


def lean_runtime():
    compiler = checked("lean")
    base = LEANROOT / "lib/lean"
    need(tree(LEANROOT, base.glob("*.dylib")) == PINS["shared"], "The Lean shared libraries changed.")
    paths = [p for group in ("Init", "Std") for p in (base / group).rglob("*")
             if p.suffix in (".olean", ".ir", ".private", ".server")]
    paths += [base / (name + suffix) for name in ("Init", "Std")
              for suffix in (".olean", ".ir", ".olean.private", ".olean.server")]
    need(tree(LEANROOT, paths) == PINS["modules"], "Lean's standard library changed.")
    return compiler


def browser_runtime():
    node = checked("node")
    need((DRIVER.parent / "playwright-core").resolve(strict=True) == CORE and
         tree(DRIVER) == PINS["driver"] and tree(CORE) == PINS["core"] and tree(BROWSER) == PINS["browser"],
         "The component browser or its driver changed.")
    return node, DRIVER, BROWSER / "Contents/MacOS/Google Chrome for Testing"


def wants_browser(env, args):
    if args[0] == "doctor":
        return True
    if args[0] not in ("check","review","evidence") or "--feature" not in args:
        return False
    try:
        fid = args[args.index("--feature")+1]
        path = Path(env["TMPDIR"]).parent / "kit/iceblock/profiles"
        file = path / hashlib.sha256(os.fsencode(args[1])).hexdigest() / fid / "driver.json"
        return (file.resolve() == file and file.is_relative_to(path) and file.stat().st_size <= 16384
                and json.loads(file.read_bytes()).get("kind") == "browser")
    except (OSError, KeyError, TypeError, ValueError, AttributeError, IndexError):
        return False


@contextmanager
def command_environment(base, program, args):
    """Make upstream optional tools visible only to the exact Iceblock commands that use them."""
    verb = args[0] if args else None
    if program == "frostbolt/bin/frostbolt" or verb not in ("doctor", "review", "check", "bench", "metrics", "evidence"):
        yield base
        return
    with tempfile.TemporaryDirectory(prefix="ice-home-", dir=base["TMPDIR"]) as d:
        profile = Path(d)
        env = dict(base, HOME=d)
        bins = []
        if verb in ("doctor", "bench"):
            for name in ("node", "lean"):
                try:
                    if name == "lean":
                        checked("lake")
                        lean_runtime()
                    bins.append(str(checked(name).parent))
                except (OSError, ValueError):
                    pass
        if verb=="doctor":
            # Never fall through to an Elan proxy that could fetch a missing
            # toolchain while we are only checking what is installed.
            shims=profile/"bin"
            shims.mkdir(mode=0o700)
            for name in ("elan","z3"):
                try:(shims/name).symlink_to(checked(name))
                except (OSError, ValueError):pass
            env["PATH"]=os.pathsep.join([*bins,str(shims),"/usr/bin","/bin"])
        else:
            env["PATH"]=os.pathsep.join([*bins,base["PATH"]])
        # 0.6 locates its optional driver in these two private-home slots. Leave
        # the system profile and the actual Codex installation entirely alone.
        if wants_browser(base, args):
            try:
                _, module, exe = browser_runtime()
                link = profile/".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright"
                link.parent.mkdir(mode=0o700, parents=True)
                link.symlink_to(module)
                # Chromium on macOS must start at its original app path so it can
                # locate its helpers. The fixed launcher uses no project inputs.
                launcher = profile/"Library/Caches/ms-playwright/chromium_headless_shell-1254/chrome-headless-shell-mac-arm64/chrome-headless-shell"
                launcher.parent.mkdir(mode=0o700, parents=True)
                with launcher.open("x") as output:
                    os.fchmod(output.fileno(),0o700)
                    output.write("#!/bin/sh\nexec "+shlex.quote(str(exe))+' "$@"\n')
            except (ValueError, OSError):
                pass  # Upstream reports a gap if a browser was actually required.
        yield env


def native_paths(requested):
    """Resolved, reviewed optional dependencies for durable, owner-authorized native tests."""
    result = {}
    apple = {"swift", "swift-test", "xcodebuild", "xcresulttool", "lldb", "xctrace"}
    for name in sorted(set(requested)):
        if name in ("lake", "lean", "elan", "z3", "node"):
            if name in ("lean", "lake"):
                lean_runtime()
            path = checked(name)
        elif name in ("playwright", "chromium"):
            _,driver,exe=browser_runtime()
            path=driver if name=="playwright" else exe
            result[name]=dict(path=str(path),sha256=PINS["driver" if name=="playwright" else "browser"])
            continue
        elif name in apple:
            p = subprocess.run(["/usr/bin/xcrun", "--find", name], env={"PATH":"/usr/bin:/bin"},
                               cwd="/", text=True, capture_output=True, timeout=12)
            path = Path(p.stdout.strip())
            need(p.returncode == 0 and path.resolve(strict=True).is_relative_to(
                Path("/Applications/Xcode.app/Contents/Developer")) and path.is_file() and os.access(path,os.X_OK),
                "Select the reviewed Xcode installation.")
        else:
            raise Unavailable("Unsupported verification tool.")
        result[name] = dict(path=str(path), sha256=filehash(path))
    return result


def reviewed_environment(names):
    """Bind explicitly selected verification tools into a reviewed native procedure."""
    need(names and len(names)==len(set(names))<=14,"Name each verification tool once.")
    rows=native_paths(names)
    paths={"FROSTBOLT_"+name.upper().replace("-","_"):v["path"] for name,v in rows.items()}
    paths["FROSTBOLT_TOOL_SET"]=",".join(sorted(rows))
    paths["FROSTBOLT_TOOL_SHA256"]=hashlib.sha256(
        json.dumps(rows,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return paths


def verify_environment(env):
    if "FROSTBOLT_TOOL_SET" in env:
        expected=reviewed_environment(env["FROSTBOLT_TOOL_SET"].split(","))
        need(all(env.get(k)==v for k,v in expected.items()),
             "A reviewed native tool changed. Review the procedure again.")
