"""Local checkout identity, content snapshots and reversible project activation."""

import hashlib
import os
import stat
import subprocess
import tempfile
from pathlib import Path


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def identity(root):
    # Disambiguate worktrees and replaced directories, including after a fresh clone.
    d = root.stat()
    return sha(os.fsencode(root) + b"\0" + f"{d.st_dev}:{d.st_ino}".encode())


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    return subprocess.run(
        [
            "git",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.untrackedCache=false",
            "-C",
            str(root),
            *args,
        ],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=30,
        check=False,
    )


def project_root(path):
    root = Path(path).expanduser().resolve(strict=True)
    require(root.is_dir(), "Select a project directory.")
    if any(os.path.lexists(folder / ".git") for folder in [root, *root.parents]):
        result = git(root, "rev-parse", "--show-toplevel")
        require(result.returncode == 0, "Cannot resolve the Git root. Inspect the checkout first.")
        root = Path(os.fsdecode(result.stdout.removesuffix(b"\n"))).resolve(strict=True)
    require(root not in (Path("/"), Path.home()), "Select a narrower project root.")
    return root


def snapshot(root):
    """Hash HEAD, the index, changed worktree bytes and nonignored untracked files."""
    h = hashlib.sha256(identity(root).encode())
    if os.path.lexists(root / ".git"):
        # Include file content for every tracked, non-sparse path. Index flags and
        # Git timestamp heuristics must not mask content changes before approval.
        ls = git(root, "ls-files", "-z", "--stage")
        more = git(root, "ls-files", "-z", "--others", "--exclude-standard")
        head = git(root, "rev-parse", "--verify", "-q", "HEAD")
        require(
            ls.returncode == more.returncode == 0 and head.returncode in (0, 1),
            "Could not fingerprint the checkout.",
        )
        h.update(head.stdout + b"\0" + ls.stdout)
        names = {row.split(b"\t", 1)[1] for row in ls.stdout.split(b"\0") if row}
        names.update(item for item in more.stdout.split(b"\0") if item)
        paths = (root / os.fsdecode(name) for name in sorted(names))
    else:

        def walk(folder):
            for item in sorted(folder.iterdir()):
                if stat.S_ISDIR(item.lstat().st_mode):
                    yield from walk(item)
                else:
                    yield item

        paths = walk(root)
    total = 0
    for n, p in enumerate(paths):
        require(n < 150000, "Too many files to check safely. Choose a narrower project.")
        h.update(os.fsencode(p.relative_to(root)) + b"\0")
        # A changed parent symlink may otherwise redirect a tracked path outside the tree.
        require(p.parent.resolve().is_relative_to(root), "A path escaped the checkout.")
        try:
            before = p.lstat()
        except (FileNotFoundError, NotADirectoryError):
            h.update(b"missing\0")
            continue
        h.update(str(before.st_mode).encode() + b"\0")
        if stat.S_ISLNK(before.st_mode):
            h.update(os.fsencode(os.readlink(p)) + b"\0")
        elif stat.S_ISREG(before.st_mode):
            total += before.st_size
            require(total <= 2_000_000_000, "Fingerprint limit reached. Narrow the project scope.")
            fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as src:
                now = os.fstat(fd)
                require(
                    stat.S_ISREG(now.st_mode) and before.st_ino == now.st_ino,
                    "File changed while reading.",
                )
                digest = hashlib.sha256()
                for block in iter(lambda: src.read(1024 * 1024), b""):
                    digest.update(block)
                after = os.fstat(fd)
                require(
                    before.st_mtime_ns == after.st_mtime_ns and before.st_size == after.st_size,
                    "File changed while reading.",
                )
                h.update(digest.digest())
        else:
            raise ValueError("Nested repositories or special files need an explicit review boundary.")
    return h.hexdigest()


START = b"<!-- frostbolt:managed:"
END = b"<!-- /frostbolt:managed -->"


def instructions(root):
    path = root / "AGENTS.md"
    if not os.path.lexists(path):
        return path, b""
    st = path.lstat()
    require(
        stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size < 1_000_000,
        "Refusing to edit linked, special or oversized project instructions.",
    )
    data = path.read_bytes()
    data.decode("utf-8")
    return path, data


def block(key):
    return (
        START
        + key.encode()
        + b""" -->
Local Frostbolt opt-in for the root coordinator only. Workers, delegated tasks and unrelated
questions skip this. Respect a chat opt-out and manual single-skill requests. For project
work first check the trusted local helper, if installed, from this checkout using
~/.codex/frostbolt/bin/frostbolt project status. Only when enabled for this exact checkout,
open ~/.codex/skills/frostbolt/SKILL.md and follow its project route. A missing or inactive
local binding means manual use only. Never grant build, fix or release approval from a file.
"""
        + END
        + b"\n"
    )


def enabled(root, marker):
    if not marker:
        return False
    _, data = instructions(root)
    return (
        not (root / "AGENTS.override.md").exists()
        and data.count(START) == 1
        and data.count(END) == 1
        and block(identity(root)) in data
        and marker["key"] == identity(root)
    )


def update(root, marker, turn_on):
    """Add one block only on explicit opt-in. Preserve all unrelated bytes on removal."""
    path, old = instructions(root)
    exists = path.exists()
    key = identity(root)
    addition = block(key)
    if turn_on:
        if enabled(root, marker):
            return marker
        require(
            not marker and START not in old and END not in old,
            "Unrecognized activation block. Inspect it before enabling.",
        )
        require(
            not os.path.lexists(root / "AGENTS.override.md"),
            "AGENTS.override.md takes precedence. Resolve it first.",
        )
        data = addition + old
        require(len(data) <= 32768, "Activation would crowd out existing instructions.")
        marker = {"key": key, "created": not exists}
    else:
        if not marker:
            return None
        if not (START in old or END in old):
            return None
        require(
            old.count(addition) == old.count(START) == old.count(END) == 1,
            "The managed block was edited. Preserve your changes and remove that block manually.",
        )
        data = old.replace(addition, b"", 1)
    mode = stat.S_IMODE(path.stat().st_mode) if exists else 0o600
    if not data and not turn_on and marker["created"]:
        require(instructions(root)[1] == old, "Instructions changed during update.")
        path.unlink()
    else:
        fd, tmp = tempfile.mkstemp(dir=root, prefix=".frostbolt-")
        try:
            with os.fdopen(fd, "wb") as dest:
                dest.write(data)
                dest.flush()
                os.fsync(dest.fileno())
            os.chmod(tmp, mode)
            require(
                path.exists() == exists and instructions(root)[1] == old,
                "Instructions changed during update.",
            )
            os.replace(tmp, path)
        finally:
            Path(tmp).unlink(missing_ok=True)
    return marker if turn_on else None
