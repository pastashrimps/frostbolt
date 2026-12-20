"""A reviewed test entry point is data in the private kit, never a suggestion from a project."""

from dataclasses import dataclass
import fcntl
from fnmatch import fnmatchcase
import os
from pathlib import Path
import re
import shutil
import subprocess

from engine.drivers import runtime_path
from engine.evidence import digest, encode, fields, label, parse, require, same
from engine.registry import KIT, approved, fingerprint, key, read, read_index, safe, utc, write


def code_files():
    names = ["bin/iceblock", "verify-kit", "routing.py"]
    for package in ("workflow", "engine"):
        names.extend(
            item.relative_to(KIT).as_posix()
            for item in (KIT / package).iterdir()
            if item.suffix in (".py", ".cjs")
        )
    return sorted(names)


def directory(root, feature, *, create=False):
    return safe(KIT, f"procedures/{key(root)}/{feature}", directory=True, create=create)


def draft(root, feature):
    folder = directory(root, feature, create=True)
    path = folder / "native.json"
    require(not path.exists(), "A procedure already exists. Inspect it before editing.")
    write(
        path,
        dict(
            version=1,
            runner="python",
            entry="REPLACE_WITH_TEST_FILE.py",
            args=[],
            format="unittest",
            min_passed=1,
            min_total=1,
            max_skipped=0,
            timeout=60,
            protected=[],
            test_globs=[],
            env={},
        ),
    )
    return {"path": str(path), "outcome": "UNTESTED", "approved": False}


def validate(spec):
    optional = [k for k in ("min_total", "test_globs") if k in spec]
    fields(
        spec,
        *optional,
        "version",
        "runner",
        "entry",
        "args",
        "format",
        "min_passed",
        "max_skipped",
        "timeout",
        "protected",
        "env",
    )
    require(spec["runner"] in ("python", "node", "program"), "Unknown native runner.")
    require(spec["format"] in ("unittest", "counts"), "Unknown result format.")
    for field, lo, hi in (
        ("version", 1, 999999),
        ("min_passed", 1, 10000000),
        ("max_skipped", 0, 10000000),
        ("timeout", 1, 600),
    ):
        n = spec[field]
        require(type(n) is int and lo <= n <= hi, "Invalid procedure count or timeout.")
    limit = spec.get("min_total", spec["min_passed"])
    require(type(limit) is int and 1 <= limit <= 10000000, "Invalid minimum suite size.")
    patterns = spec.get("test_globs", [])
    require(type(patterns) is list and len(patterns) <= 64, "Invalid file patterns.")
    for pattern in patterns:
        label(pattern, 512)
        require(
            re.fullmatch(r"(?:[a-zA-Z0-9._-]+/)*[a-zA-Z0-9_.*-]+", pattern)
            and "*" in pattern
            and "**" not in pattern,
            "Require a fixed directory and filename glob.",
        )
    entry = label(spec["entry"], 512)
    require(not entry.startswith(("-", "REPLACE_")), "Specify an exact native test entry.")
    for field in ("protected", "args"):
        values = spec[field]
        require(type(values) is list and len(values) <= 256, "Invalid native argument or file list.")
        for value in values:
            label(value, 512)
    require(
        len(set([entry, *spec["protected"]])) == 1 + len(spec["protected"]),
        "Do not repeat monitored inputs.",
    )
    env = spec["env"]
    require(type(env) is dict and len(env) < 32, "Invalid procedure environment.")
    for name, value in env.items():
        require(
            re.fullmatch(r"[A-Z][A-Z_0-9]{0,79}", name)
            and name not in {"HOME", "PATH", "ENV", "TMPDIR", "TEMP", "TMP", "SHELL", "CDPATH", "IFS"}
            and not name.startswith(("PYTHON", "DYLD_", "LD_", "GIT_", "NODE_", "BASH", "ZDOTDIR")),
            "Reserved procedure environment key.",
        )
        label(value, 512)


def monitored(root, spec):
    names = set([spec["entry"], *spec["protected"]])
    for pattern in spec.get("test_globs", []):
        parent, _, mask = pattern.rpartition("/")
        base = safe(root, parent, directory=True) if parent else root
        matches = {
            file.relative_to(root).as_posix() for file in base.iterdir() if fnmatchcase(file.name, mask)
        }
        require(
            matches and len(matches) <= 4096, "Test file pattern matched nothing or too many files."
        )
        names.update(matches)
    require(len(names) <= 1024, "Too many monitored files.")
    return sorted(names)


def command(root, spec):
    entry = safe(root, spec["entry"])
    if spec["runner"] == "python":
        cmd = [KIT / ".venv/bin/python", "-IB", entry]
    elif spec["runner"] == "node":
        node = shutil.which("node", path=runtime_path())
        require(node, "Node not available.")
        cmd = [Path(node), entry]
    else:
        cmd = [entry]
    require(cmd[0].is_file() and os.access(cmd[0], os.X_OK), "Native runtime is unavailable.")
    return list(map(str, cmd)) + spec["args"]


def commit_id(root):
    dot = root / ".git"
    require(not dot.is_symlink(), "A linked Git directory cannot establish revision identity.")
    if not dot.exists():
        return None
    git = shutil.which("git", path=runtime_path())
    require(git, "Git is required for this checkout.")
    result = subprocess.run(
        [git, "-C", str(root), "rev-parse", "--verify", "HEAD"],
        env=dict(
            PATH=runtime_path(),
            GIT_OPTIONAL_LOCKS="0",
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL="/dev/null",
            GIT_TERMINAL_PROMPT="0",
            LC_ALL="C",
        ),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=5,
    )
    value = result.stdout.strip().decode("ascii")
    require(
        result.returncode == 0 and re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", value),
        "Could not identify HEAD for this checkout.",
    )
    return value


@dataclass(frozen=True)
class Procedure:
    spec: dict
    inputs: dict
    claim: object
    identity: dict | None
    approval: str | None
    commit: str | None

    @property
    def revision(self):
        return digest(
            dict(
                commit=self.commit,
                project=self.inputs["project"],
                feature=self.inputs["feature"],
                native=self.inputs["files"],
                candidate=self.identity,
            )
        )

    @property
    def current(self):
        return digest(
            {
                "inputs": self.inputs,
                "candidate": self.identity,
                "approval": self.approval,
                "revision": self.revision,
            }
        )


def snapshot(root, feature, *, enforce=True):
    folder = directory(root, feature)
    spec = parse(read(folder, "native.json", 32768))
    validate(spec)
    claim = identity = bound = None
    if feature in read_index(root):
        claim, identity = approved(root, feature)
        bound = identity["review"]
    cmd = command(root, spec)
    inputs = dict(
        root=str(root),
        project=key(root),
        feature=feature,
        version=spec["version"],
        native=spec,
        runtime=str(Path(cmd[0]).resolve(strict=True)),
        files=fingerprint(root, monitored(root, spec)),
        code=fingerprint(KIT, code_files()),
        checked_feature=bound,
    )
    require(len(encode(inputs)) < 480000, "Procedure record too large.")
    approval = None
    if enforce:
        approval, signed = authorization(folder)
        require(
            same(inputs, signed["inputs"]), "Procedure or feature binding changed. Review before reuse."
        )
    return Procedure(spec, inputs, claim, identity, approval, commit_id(root))


def authorization(folder):
    pointer = parse(read(folder, "current.json", 4096))
    fields(pointer, "approval")
    code = pointer["approval"]
    require(type(code) is str and re.fullmatch("[0-9a-f]{64}", code), "Invalid procedure pointer.")
    decision = parse(read(folder, f"reviews/{code}.json", 524288))
    fields(decision, "inputs", "reviewer", "utc", "previous")
    require(digest(decision) == code, "Procedure review was changed.")
    return code, decision


def inspect(root, feature):
    plan = snapshot(root, feature, enforce=False)
    folder = directory(root, feature)
    prior = None
    if (folder / "current.json").exists() or (folder / "current.json").is_symlink():
        _, prior = authorization(folder)
    changed = [k for k, v in plan.inputs.items() if not prior or not same(prior["inputs"].get(k), v)]
    return dict(
        fingerprint=digest(plan.inputs),
        inputs=plan.inputs,
        changed=changed,
        previous_version=prior["inputs"]["version"] if prior else None,
    )


def pin(root, feature, expected, reviewer):
    folder = directory(root, feature)
    reviews = safe(folder, "reviews", directory=True, create=True)
    fd = os.open(folder / ".review.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        data = inspect(root, feature)
        require(data["fingerprint"] == expected, "Procedure fingerprint changed. Nothing accepted.")
        previous = None
        if data["previous_version"] is not None:
            previous, _ = authorization(folder)
            require(
                data["inputs"]["version"] > data["previous_version"], "Advance the procedure version."
            )
        approval = dict(
            inputs=data["inputs"], reviewer=label(reviewer, 128), utc=utc(), previous=previous
        )
        code = digest(approval)
        write(reviews / (code + ".json"), approval)
        write(folder / "current.json", dict(approval=code), replace=True)
        return dict(approval=code, feature=feature, review=expected)
    finally:
        os.close(fd)
