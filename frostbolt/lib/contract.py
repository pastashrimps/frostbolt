"""Validation shared by the CLI, immutable revisions and evidence intake."""

import json
import os
import re
import secrets
import stat
from datetime import UTC, datetime
from pathlib import Path

from checkout import require, sha


def now():
    return datetime.now(UTC).isoformat()


def compact(obj):
    return json.dumps(
        obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False, sort_keys=True
    )


def digest(obj):
    return sha(compact(obj).encode())


def token():
    return secrets.token_hex(24)


def clip(value):
    require(
        type(value) is str and 0 < len(value.strip()) <= 1800 and "\0" not in value,
        "Use a nonempty summary of at most 1800 characters.",
    )
    return value.strip()


def name(value):
    require(type(value) is str and re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", value), "Invalid ID.")
    return value


def fields(obj, *keys):
    require(type(obj) is dict and set(obj) == set(keys), "Expected fields " + ", ".join(keys))


def items(values, validate=clip):
    require(type(values) is list, "Expected a list.")
    result = [validate(v) for v in values]
    require(len(set(result)) == len(result), "Duplicate entry.")
    return result


def decode(data):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "Duplicate JSON key.")
        return obj

    value = json.loads(data, object_pairs_hook=unique)
    compact(value).encode()  # Reject infinities, invalid Unicode and NaN.
    return value


def relative(value):
    require(
        type(value) is str
        and value == clip(value)
        and not value.startswith("/")
        and not {"", ".", "..", ".git"}.intersection(value.split("/"))
        and "\\" not in value,
        "Expected an exact relative path without traversal.",
    )
    return value


def absolute(value):
    path = Path(value)
    require(
        path.is_absolute()
        and path.as_posix() == str(value)
        and path.resolve() == path
        and path not in (Path("/"), Path.home()),
        "Select a narrow absolute, canonical, unlinked path.",
    )
    return path


def document(path):
    path = absolute(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
        info = os.fstat(src.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Expected an unlinked file.")
        data = src.read(4_194_305)
        require(0 < len(data) <= 4_194_304, "Missing or oversized JSON. Link large evidence.")
        require(path.stat().st_ctime_ns == info.st_ctime_ns, "File changed during intake.")
    return decode(data)


def separate(left, right):
    return not left.is_relative_to(right) and not right.is_relative_to(left)


def scope(root, path):
    spec = path if type(path) is dict else document(path)
    fields(
        spec,
        "package",
        "protected",
        "scratch",
        "forbidden",
        "constraints",
        "changes",
        "inputs",
        "policy",
        "exceptions",
    )
    for key in ("constraints", "forbidden", "exceptions"):
        spec[key] = items(spec[key])
    spec["policy"] = clip(spec["policy"])
    scratch = absolute(spec["scratch"])
    require(scratch.is_dir() and separate(root, scratch), "Choose separate existing scratch space.")
    package = absolute(spec["package"]) if spec["package"] is not None else None
    if package:
        require(
            separate(package, root) and separate(package, scratch),
            "Use one distinct package destination outside source and scratch.",
        )
    allowed = items(spec["changes"], relative)
    for key in ("protected", "inputs"):
        for fixed in items(spec[key], absolute):
            require(
                separate(fixed, scratch) and (not package or separate(fixed, package)),
                "Protected paths and inputs must be separate from outputs.",
            )
            require(
                fixed != root and not root.is_relative_to(fixed), "Use a narrower protected path."
            )
            require(fixed.exists(), "Resolve all protected paths and inputs.")
            for entry in allowed:
                if entry.startswith("source/"):
                    require(
                        separate(fixed, root / entry[7:]), "Change would overlap a fixed input."
                    )
    for entry in allowed:
        require(
            entry.startswith("source/")
            or (package and (entry == "package" or entry.startswith("package/"))),
            "List exact source/ or package/ changes only.",
        )
    return spec


def target(value, boundary):
    relative(value)
    require(
        value.startswith("source/")
        or (boundary["package"] and (value == "package" or value.startswith("package/"))),
        "Name the actual source or package.",
    )
    return value


def proposal(root, boundary, path):
    record = document(path)
    fields(record, "plan", "claims", "checks", "new_tests")
    frozen = {absolute(record["plan"]), absolute(path)}
    claims, features, checks, required = set(), set(), set(), set()
    for claim in record["claims"]:
        fields(
            claim, "id", "behavior", "feature", "positive", "negative", "expectation", "alternative"
        )
        key = name(claim["id"])
        require(key not in claims, "Repeated claim.")
        claims.add(key)
        if claim["feature"] is not None:
            feature = name(claim["feature"])
            require(feature not in features, "Require a separate matching feature per claim.")
            features.add(feature)
        for item in ("behavior", "positive", "negative"):
            clip(claim[item])
        require(
            claim["positive"] != claim["negative"], "Distinguish positive and negative examples."
        )
        if claim["alternative"] is not None:
            alternative = claim["alternative"]
            if "check" in alternative:
                fields(alternative, "kind", "reason", "method", "check", "stage")
                name(alternative["check"])
                require(
                    alternative["stage"] in ("build", "review")
                    and (alternative["stage"] == "build" or alternative["kind"] == "untestable"),
                    "Choose the exact phase of the behavioral alternative.",
                )
            else:
                fields(alternative, "kind", "reason", "method")
            require(
                alternative["kind"] in ("already-passes", "untestable"), "Review the TDD exception."
            )
            clip(alternative["reason"])
            clip(alternative["method"])
        frozen.add(absolute(claim["expectation"]))
    oracles = {Path(c["expectation"]) for c in record["claims"]}
    for check in record["checks"]:
        fields(
            check,
            "id",
            "claim",
            "category",
            "required",
            "method",
            "procedure",
            "target",
            "dependencies",
        )
        key = name(check["id"])
        require(key not in checks and check["claim"] in claims, "Duplicate or unrelated check.")
        checks.add(key)
        require(
            check["category"] in ("behavior", "style", "lint", "types", "build", "tests")
            and type(check["required"]) is bool,
            "Choose a check category and requirement.",
        )
        require(check["method"] in ("bytes", "external", "json"), "Unknown procedure method.")
        if check["method"] == "external":
            capture = document(check["procedure"])
            fields(capture, "executable", "arguments", "stdin")
            require(absolute(capture["executable"]).is_file(), "Resolve the reviewed executable.")
            require(
                capture["stdin"] is None or capture["stdin"] in boundary["inputs"],
                "Include the effective input in scope.",
            )
            require(
                type(capture["arguments"]) is list
                and "@entry" in capture["arguments"]
                and all(type(v) is str for v in capture["arguments"]),
                "Missing entry argument.",
            )
        if check["method"] == "json":
            require(len(check["dependencies"]) <= 1, "At most one JSON dependency.")
        if check["method"] == "bytes":
            require(not check["dependencies"], "Byte comparisons take one file.")
        target(check["target"], boundary)
        items(check["dependencies"], lambda value: target(value, boundary))
        for item in (check["target"], *check["dependencies"]):
            if item.startswith("source/"):
                require(
                    root / item[7:] not in oracles,
                    "The subject cannot serve as its own expectation.",
                )
        frozen.add(absolute(check["procedure"]))
        if check["required"] and check["category"] == "behavior":
            required.add(check["claim"])
    require(claims and required == claims, "Each claim needs a required behavioral check.")
    for claim in record["claims"]:
        waiver = claim["alternative"]
        if waiver:
            eligible = [
                c["id"]
                for c in record["checks"]
                if c["category"] == "behavior" and c["claim"] == claim["id"]
            ]
            require(
                waiver["check"] in eligible if "check" in waiver else len(eligible) == 1,
                "Bind the alternative to one exact behavior and stage.",
            )
    require(type(record["new_tests"]) is dict, "Map new test names to reviewed references.")
    for item, reference in record["new_tests"].items():
        require(
            item in boundary["changes"]
            and item.startswith("source/")
            and not (root / item[7:]).exists(),
            "List only proposed new tests.",
        )
        frozen.add(absolute(reference))
    for fixed in frozen:
        require(
            fixed.is_file()
            and separate(fixed, Path(boundary["scratch"]))
            and (not boundary["package"] or separate(fixed, Path(boundary["package"]))),
            "Resolve plan, checker and independent expectations outside writable outputs.",
        )
        for item in boundary["changes"]:
            if item.startswith("source/"):
                require(separate(fixed, root / item[7:]), "Do not edit a trusted reference.")
    return dict(record, location=str(path))
