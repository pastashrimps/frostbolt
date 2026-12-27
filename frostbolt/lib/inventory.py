"""Closed inventories. Hash contents, retain identities and reject partial walks."""

import hashlib
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

from checkout import git, identity, require, sha
from contract import absolute, digest, document, relative

READ_FAILURES = (
    OSError,
    ValueError,
    RuntimeError,
    TypeError,
    KeyError,
    IndexError,
    subprocess.SubprocessError,
)


def stamp(info):
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_ctime_ns,
        info.st_mtime_ns,
        info.st_size,
    )


def content(path, *, keep=False):
    """Read from one descriptor. Optional immutable bytes are the actual check input."""
    before = path.lstat()
    require(
        stat.S_ISREG(before.st_mode) and before.st_nlink == 1,
        f"Refusing linked or special input {path}.",
    )
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "rb") as src:
        require(stamp(os.fstat(src.fileno())) == stamp(before), "Changed before opening.")
        h = hashlib.sha256()
        chunks = []
        for block in iter(lambda: src.read(1024 * 1024), b""):
            h.update(block)
            if keep:
                chunks.append(block)
        require(
            stamp(os.fstat(src.fileno())) == stamp(before) == stamp(path.lstat()),
            f"Input changed during read {path}.",
        )
    return h.hexdigest(), b"".join(chunks) if keep else None


def tree(path, *, source=False, missing=False):
    root = absolute(path)
    if missing and not os.path.lexists(root):
        require(root.parent.is_dir(), "Missing output parent.")
        return {}
    inventory, seen = {}, {}

    def walk(item, name):
        before = item.lstat()
        seen[item] = stamp(before)
        entry = inventory[name] = {
            "mode": before.st_mode,
            "identity": [before.st_dev, before.st_ino],
        }
        if stat.S_ISDIR(before.st_mode):
            fd = os.open(item, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
            try:
                require(stamp(os.fstat(fd)) == stamp(before), "Directory changed while opening.")
                for child in sorted(os.listdir(fd)):
                    if source and not name and child == ".git":
                        continue
                    require(child != ".git", "Nested checkout. Define a narrower project first.")
                    walk(item / child, f"{name}/{child}" if name else child)
                require(
                    stamp(os.fstat(fd)) == stamp(before), "Directory changed during enumeration."
                )
            finally:
                os.close(fd)
        else:
            record, _ = content(item)
            entry.update(sha256=record, size=before.st_size, changed=before.st_ctime_ns)

    walk(root, "")
    for item, before in seen.items():
        require(stamp(item.lstat()) == before, f"Concurrent change at {item}.")
    return inventory


def index(root):
    if not os.path.lexists(root / ".git"):
        return None
    require(not (root / ".git").is_symlink(), "Linked Git metadata.")
    tracked = git(root, "ls-files", "-z", "--stage")
    head = git(root, "rev-parse", "--verify", "-q", "HEAD")
    require(tracked.returncode == 0 and head.returncode in (0, 1), "Cannot verify HEAD or index.")
    entries = {}
    for row in tracked.stdout.split(b"\0"):
        if not row:
            continue
        item, path = row.split(b"\t", 1)
        require(
            item.endswith(b" 0") and not item.startswith(b"160000"),
            "Resolve conflicts or choose a checkout without submodules.",
        )
        entries[os.fsdecode(path)] = item.decode("ascii")
    staged = git(
        root,
        "diff",
        "--cached",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--name-only",
        "-z",
        "--",
    )
    require(staged.returncode == 0, "Cannot identify the staged deliverable.")
    return {
        "head": head.stdout.decode().strip(),
        "entries": entries,
        "staged": [os.fsdecode(p) for p in staged.stdout.split(b"\0") if p],
    }


def staged_issue(root, source):
    """Do not certify a staged output by testing different working bytes."""
    index_state = source["git"]
    if not index_state:
        return None
    for name in index_state["staged"]:
        item = index_state["entries"].get(name)
        current = source["files"].get(name)
        if item is None and current is None:
            continue  # A consistent deletion.
        if item and current and "sha256" in current:
            mode, oid, _ = item.split()
            expected = "100755" if current["mode"] & stat.S_IXUSR else "100644"
            # Read the blob by its frozen ID. Never run a checkout filter or project script.
            blob = git(root, "cat-file", "blob", oid)
            if mode == expected and blob.returncode == 0 and sha(blob.stdout) == current["sha256"]:
                continue
        return f"Staged output differs from the working candidate at {name}. Reconcile both."
    return None


def checkout(root):
    before = index(root)
    files = tree(root, source=True)
    require(index(root) == before, "Git changed during enumeration.")
    return {"key": identity(root), "files": files, "git": before}


def snapshot(root):
    return digest(checkout(root))


def subjects(root, scope, *, planned=False):
    state = {"source": checkout(root)}
    if scope["package"]:
        state["package"] = tree(scope["package"], missing=planned)
    return state


def anchors(root, scope, spec=None):
    """Read protected roots separately. Scratch contents are intentionally mutable."""
    scratch = absolute(scope["scratch"])
    require(scratch.is_dir(), "Reconcile unavailable scratch.")
    record = {
        "scratch": identity(scratch),
        "destination": identity(absolute(scope["package"]).parent) if scope["package"] else None,
        "protected": {path: tree(path) for path in scope["protected"]},
        "inputs": {path: tree(path) for path in scope["inputs"]},
    }
    if spec:
        helper = Path(__file__).resolve().parents[1]
        record["runner"] = {
            str(path): tree(path)
            for path in (helper / "bin", helper / "lib", Path(sys.executable).resolve(strict=True))
        }
        paths = {spec["location"], spec["plan"], *spec["new_tests"].values()}
        paths.update(c["expectation"] for c in spec["claims"])
        paths.update(c["procedure"] for c in spec["checks"])
        paths.update(
            document(c["procedure"])["executable"]
            for c in spec["checks"]
            if c["method"] == "external"
        )
        record["references"] = {path: tree(path)[""] for path in paths}
        features = [c["feature"] for c in spec["claims"] if c["feature"]]
        if features:
            record["iceblock"] = iceblock(root, features)
            fixed = set(record["iceblock"]["protected"])
            require(
                not fixed.intersection(scope["changes"]),
                "A trusted procedure cannot be an edit target.",
            )
    return record


def iceblock(root, features):
    """Only approved profile, procedure and verifier locations. Never scan run history."""
    kit = (Path(__file__).resolve().parents[2] / "iceblock").resolve()
    project = sha(os.fsencode(root))
    if not kit.exists():
        return {"protected": {}, "sources": {}, "files": {}}
    paths = [
        kit / "approvals" / project,
        kit / "engine",
        kit / "workflow",
        kit / "bin",
        kit / "verify-kit",
        kit / "routing.py",
    ]
    protected, sources = {}, {}
    for feature in features:
        procedure = kit / "procedures" / project / feature
        profile = kit / "profiles" / project / feature
        paths.extend((procedure, profile))
        fixed = set()
        # Iceblock remains the verifier. Read only the known, pinned dependency locations.
        if (procedure / "current.json").is_file():
            code = document(procedure / "current.json")["approval"]
            require(re.fullmatch("[a-f0-9]{64}", code), "Invalid procedure pointer.")
            reviewed = document(procedure / "reviews" / (code + ".json"))
            fixed.update(reviewed["inputs"]["files"])
            paths.append(absolute(reviewed["inputs"]["runtime"]))
        if (profile / "claim.json").is_file():
            claim = document(profile / "claim.json")
            fixed.update(claim["requirement"]["references"])
            sources[feature] = ["source/" + relative(p) for p in claim["sources"]]
        for path in fixed:
            protected["source/" + relative(path)] = tree(root / path)
    return {
        "protected": protected,
        "sources": sources,
        "files": {str(p): tree(p) if os.path.lexists(p) else None for p in paths},
    }


def freeze(root, s):
    s["baseline"] = subjects(root, s["scope"], planned=s["kind"] != "qa")
    s["snapshot"] = digest(s["baseline"]["source"])
    s["anchors"] = anchors(root, s["scope"])


def drift(root, s):
    try:
        if anchors(root, s["scope"], s.get("proposal")) != s["anchors"]:
            return (
                "Protected state, input, plan, procedure or expectation changed. Return to design.",
                True,
            )
    except READ_FAILURES as exc:
        return f"Cannot verify the design inputs. {exc}"[:300], True
    try:
        current = subjects(root, s["scope"], planned="candidate" not in s)
        if current != s.get("candidate", s["baseline"]):
            return (
                "Source or package changed outside the approved step. Reconcile before dispatch.",
                False,
            )
        if "candidate" in s:
            return staged_issue(root, current["source"]), False
    except READ_FAILURES as exc:
        return f"Incomplete inventory. {exc}"[:300], False
    return None, False


def differences(before, after):
    """Compute actual changed entries, including staged-only work and removals."""
    result = set()
    for area in ("source", "package"):
        left, right = before.get(area, {}), after.get(area, {})
        if area == "source":
            old, new = left["git"] or {}, right["git"] or {}
            require(
                left["key"] == right["key"] and old.get("head") == new.get("head"),
                "Checkout or HEAD changed. Reconcile before continuing.",
            )
            index_a, index_b = old.get("entries", {}), new.get("entries", {})
            result.update(
                f"source/{key}"
                for key in index_a.keys() | index_b.keys()
                if index_a.get(key) != index_b.get(key)
            )
            left, right = left["files"], right["files"]
        for key in left.keys() | right.keys():
            if left.get(key) != right.get(key):
                result.add(f"{area}/{key}" if key else area)
    return sorted(result)


def scope_issue(root, s, current):
    try:
        if anchors(root, s["scope"], s["proposal"]) != s["anchors"]:
            return "Protected state, procedure, expectation or input changed. Return to design."
        changes = differences(s["baseline"], current)
        permitted = s["repair"] if s["phase"] == "repair" else s["scope"]
        outside = sorted(set(changes) - set(permitted["changes"]))
        if outside:
            return "Unapproved changes. Reconcile " + ", ".join(outside)[:220]
        mismatch = staged_issue(root, current["source"])
        if mismatch:
            return mismatch
        for item, reference in s["proposal"]["new_tests"].items():
            row = current["source"]["files"].get(item[7:], {})
            if row.get("sha256") != s["anchors"]["references"][reference]["sha256"]:
                return f"New test differs from the reviewed case at {item}."
    except READ_FAILURES as exc:
        return f"Cannot reconcile inputs. {exc}"[:300]
    return None


def equivalent(old, new):
    """Restored subjects may have new file identities but must keep all covered content."""

    def strip(entries):
        return {
            name: {k: v for k, v in item.items() if k not in ("identity", "changed")}
            for name, item in entries.items()
        }

    def values(subject):
        source = subject["source"]
        return (
            source["key"],
            source["git"],
            strip(source["files"]),
            strip(subject.get("package", {})),
        )

    return values(old) == values(new)


def lineage(subject, scope, *, authored=False):
    """Track whole trees and individual package outputs, including narrowed and copied files."""
    keys = {subject["source"]["key"]}
    for files in (subject["source"]["files"], subject.get("package", {})):
        values = {name: item["sha256"] for name, item in files.items() if "sha256" in item}
        if values:
            keys.add(digest(values))
    if scope["package"]:
        target = Path(scope["package"])
        keys.add(digest(["output", str(target)]))
        for path, item in subject.get("package", {}).items():
            if authored and ("package/" + path if path else "package") not in scope["changes"]:
                continue  # A shared, unchanged license or data file is not the worker's output.
            if "sha256" in item:
                keys.add(digest(["output", str(target / path)]))
                keys.add(digest(["file", item["sha256"]]))
        if authored:
            for path in scope["changes"]:
                if path.startswith("package/"):
                    keys.add(digest(["output", str(target / path[8:])]))
    return keys
