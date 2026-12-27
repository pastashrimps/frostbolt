"""Check a Frostbolt source snapshot and preview or create a fresh user installation."""

import argparse
import os
import re
import sys
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
GUIDES = ("frostbolt", "altertime", "grill-with-docs", "tdd", "iceblock", "diagnosing-bugs")
PARTS = ("frostbolt", "iceblock", *("skills/" + key for key in GUIDES))
COMMANDS = {
    "frostbolt": "frostbolt/bin/frostbolt",
    "iceblock": "iceblock/bin/iceblock",
    "verify-kit": "iceblock/verify-kit",
}
REQUIRED = {
    "install.py",
    "README.md",
    "docs/GETTING_STARTED.md",
    "THIRD_PARTY_NOTICES.md",
    "docs/MATT-POCOCK-LICENSE.txt",
    "skills/frostbolt/references/dispatch.md",
    "skills/frostbolt/references/records.md",
    "skills/frostbolt/references/continuation.md",
    "frostbolt/lib/coordinator.py",
    "frostbolt/lib/cli.py",
    "frostbolt/lib/contract.py",
    "frostbolt/lib/continuity.py",
    "frostbolt/lib/history.py",
    "frostbolt/lib/incidents.py",
    "frostbolt/lib/inventory.py",
    "frostbolt/lib/observations.py",
    "frostbolt/lib/quality.py",
    "frostbolt/lib/state.py",
    "frostbolt/lib/records.py",
    "frostbolt/lib/checkout.py",
    "frostbolt/lib/evidence.py",
    "frostbolt/lib/demo.py",
    "frostbolt/tests/test_boundaries.py",
    "frostbolt/tests/test_continuity.py",
    "iceblock/requirements.txt",
    "iceblock/SETUP.md",
    "iceblock/workflow/cli.py",
    "iceblock/engine/commands.py",
    "iceblock/benchmarks/quality/fixtures.py",
    *COMMANDS.values(),
}


def ensure(ok, message):
    if not ok:
        raise SystemExit(message)


def source_files():
    """Use the verified bytes for installation, even if a source file subsequently changes."""
    manifest = SOURCE / "SOURCE.sha256"
    ensure(not manifest.is_symlink() and manifest.is_file(), "Missing source manifest.")
    files = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.\-/]+)", line)
        ensure(match, "Invalid manifest row.")
        digest, name = match.groups()
        relative = Path(name)
        ensure(
            not relative.is_absolute()
            and ".." not in relative.parts
            and name == relative.as_posix()
            and not {".git", ".venv", "__pycache__"}.intersection(relative.parts),
            "Unsafe relative path.",
        )
        path = SOURCE / relative
        ensure(
            name not in files and path.resolve() == path and path.is_file(),
            "Missing, repeated or linked file " + name,
        )
        data = path.read_bytes()
        ensure(sha256(data).hexdigest() == digest, "Source differs from the manifest at " + name)
        files[name] = data
    missing = REQUIRED.difference(files)
    ensure(not missing, "Incomplete source manifest. Missing " + ", ".join(sorted(missing)))
    for guide in GUIDES:
        prefix = "skills/" + guide + "/"
        ensure(prefix + "SKILL.md" in files, "Missing guide " + guide)
        policy = files.get(prefix + "agents/openai.yaml", b"").splitlines()
        flags = [s.strip() for s in policy if b"allow_implicit_invocation:" in s]
        ensure(
            flags == [b"allow_implicit_invocation: false"],
            "Missing manual activation policy for " + guide,
        )
    # Never copy ad hoc files (including an unlisted plugin) into a runnable directory.
    for part in PARTS:
        for path in (SOURCE / part).rglob("*"):
            name = path.relative_to(SOURCE).as_posix()
            ensure(not path.is_symlink(), "Linked source file " + name)
            if path.name == ".DS_Store" or "__pycache__" in path.parts or path.is_dir():
                continue
            ensure(name in files, "Unlisted source file " + name)
    return files


def ensure_directory(path, rollback):
    if not path.exists():
        path.mkdir(mode=0o700)
        rollback.callback(path.rmdir)
    ensure(
        path.is_dir() and not path.is_symlink(), "Expected an ordinary directory at " + str(path)
    )


def install(files, apply):
    home = Path.home().resolve(strict=True)
    base = home / ".codex"
    commands = home / ".local/bin"
    discovery = home / ".agents/skills"
    parents = [base, base / "skills", home / ".local", commands, home / ".agents", discovery]
    for parent in parents:
        ensure(
            not parent.is_symlink() and (not parent.exists() or parent.is_dir()),
            "Check linked or invalid parent directory " + str(parent),
        )
    links = {commands / name: base / relative for name, relative in COMMANDS.items()}
    links.update({discovery / guide: base / "skills" / guide for guide in GUIDES})
    targets = [base / part for part in PARTS] + list(links)
    conflicts = [str(path) for path in targets if os.path.lexists(path)]
    if conflicts:
        raise SystemExit("Existing destinations. No changes made.\n" + "\n".join(conflicts))
    for path in targets:
        print("Link" if path in links else "Create", path)
    if not apply:
        print("Preview only. No files written.")
        return

    os.umask(0o077)
    # Only undo this run's exclusive creations on error. Never erase existing directories.
    with ExitStack() as rollback:
        for path in parents:
            ensure_directory(path, rollback)
        for part in PARTS:
            path = base / part
            path.mkdir(mode=0o700)
            rollback.callback(path.rmdir)
        for name, data in files.items():
            if not any(name.startswith(p + "/") for p in PARTS):
                continue
            target = base / name
            folder = base
            for piece in Path(name).parts[:-1]:
                folder = folder / piece
                ensure_directory(folder, rollback)
            with target.open("xb") as f:
                rollback.callback(target.unlink)
                f.write(data)
            target.chmod(0o700 if name in COMMANDS.values() else 0o600)
        ensure_directory(base / "iceblock/scratch", rollback)
        for link, target in links.items():
            link.symlink_to(target, target_is_directory=target.is_dir())
            rollback.callback(link.unlink)
        rollback.pop_all()
    print(
        "Installed Frostbolt, Iceblock and six skills. Follow docs/GETTING_STARTED.md for Python setup."
    )
    print("No approvals, scheduled jobs, project defaults or dependencies were installed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Verify the source manifest only.")
    group.add_argument("--apply", action="store_true", help="Install only at fresh destinations.")
    args = parser.parse_args()
    ensure(sys.version_info >= (3, 11) and os.name == "posix", "Use Python 3.11 or newer on macOS.")
    files = source_files()
    print("Verified", len(files), "listed files. A checksum does not authenticate the author.")
    if not args.check:
        install(files, args.apply)


if __name__ == "__main__":
    try:
        main()
    except (OSError, UnicodeError, RuntimeError) as error:
        raise SystemExit(f"Setup stopped. {error}") from None
