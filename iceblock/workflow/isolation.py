"""Detect accidental shared state between phases. Metadata stays local and is hashed."""

from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from engine.drivers import invoke, runtime_path
from engine.evidence import Gap, digest, fields, parse, require
from engine.registry import KIT, key, read, safe, utc, write


def inventory(root):
    if (root / ".git").exists():
        git = shutil.which("git", path=runtime_path())
        require(git, "Cannot inspect checkout changes without Git.")
        proc = subprocess.run(
            [
                git,
                "-c",
                "core.fsmonitor=false",
                "-C",
                str(root),
                "ls-files",
                "--cached",
                "--others",
                "--exclude-standard",
                "-z",
            ],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=15,
            env=dict(
                PATH=runtime_path(),
                GIT_CONFIG_NOSYSTEM="1",
                GIT_CONFIG_GLOBAL="/dev/null",
                GIT_OPTIONAL_LOCKS="0",
                GIT_TERMINAL_PROMPT="0",
                LC_ALL="C",
            ),
        )
        require(proc.returncode == 0, "Could not enumerate checkout metadata.")
        names = {os.fsdecode(item) for item in proc.stdout.split(b"\0") if item}
        # Include ignored root files such as test databases, without reading their contents.
        names.update(x.name for x in root.iterdir() if x.name != ".git" and not x.is_dir())
        return names
    names, pending = set(), [root]
    while pending:
        folder = pending.pop()
        for path in folder.iterdir():
            require(len(names) < 250000, "Tree too large for the non-Git change check.")
            names.add(str(path.relative_to(root)))
            if not path.is_symlink() and path.is_dir():
                pending.append(path)
    return names


def state(root):
    h = hashlib.sha256()
    names = inventory(root)
    for name in sorted(names):
        path = root / name
        require(
            not Path(name).is_absolute() and ".." not in Path(name).parts, "Unexpected checkout path."
        )
        # No file values, user data or file names enter the report.
        h.update(os.fsencode(name) + b"\0")
        try:
            info = path.lstat()
            stamp = (info.st_mode, info.st_size, info.st_mtime_ns, info.st_ino)
            h.update(repr(stamp).encode() + b"\0")
        except FileNotFoundError:
            h.update(b"absent\0")
    return h.hexdigest()


@contextmanager
def exclusive(root):
    path = safe(KIT, "procedures/" + key(root), directory=True, create=True)
    fd = os.open(path / ".review.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Gap("Another review is active in this checkout.") from None
        yield
    finally:
        os.close(fd)


def marker(root):
    return safe(KIT, "procedures/" + key(root), directory=True) / ".drift.json"


def incident(root):
    path = marker(root)
    if not path.exists() and not path.is_symlink():
        return None
    saved = parse(read(path.parent, path.name, 4096))
    fields(saved, "before", "feature", "approval", "run", "utc", "active")
    require(type(saved["active"]) is bool, "Invalid checkout guard.")
    return saved if saved["active"] else None


class Guard:
    def __init__(self, root, feature, plan, data):
        self.root, self.plan, self.data = root, plan, data
        self.before = state(root)
        self.feature = digest(feature)
        prior = incident(root)
        if prior:
            restored = self.before == prior["before"]
            reviewed = prior["feature"] == self.feature and prior["approval"] != plan.approval
            require(
                restored or reviewed,
                "Checkout changed during a prior review. Restore its state or have the affected procedure reviewed.",
            )
            write(marker(root), dict(prior, active=False), replace=True)
        data["tree_start"] = self.before
        self.blocked = False

    def stable(self):
        if not self.blocked:
            try:
                same = state(self.root) == self.before
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                same = False
            if not same:
                self.blocked = True
                self.data["interrupted"] = True
                write(
                    marker(self.root),
                    dict(
                        before=self.before,
                        feature=self.feature,
                        approval=self.plan.approval,
                        run=self.data["run"],
                        utc=utc(),
                        active=True,
                    ),
                    replace=True,
                )
        require(
            not self.blocked,
            "Checkout changed during review. Isolate writes, investigate concurrent edits and start clean.",
        )

    def run(self, *args):
        self.stable()
        try:
            return invoke(*args)
        finally:
            self.stable()
