"""Bounded local checks. No shell, project imports, or commands from documents."""

import sys
from pathlib import Path

from checkout import require
from contract import absolute, decode, digest, document, fields, now, token
from inventory import anchors, content, differences, staged_issue, subjects, tree


def runtime():
    paths = (Path(sys.executable).resolve(strict=True), Path(__file__).resolve())
    return {str(path): content(path)[0] for path in paths}


def resolve(root, scope, item):
    area, _, name = item.partition("/")
    return (root if area == "source" else Path(scope["package"])) / name


def lookup(table, item):
    for row in table:
        if row["id"] == item:
            return row
    raise ValueError("Unknown check. Use the reviewed procedure.")


def pinned(root, scope, state, path, keep):
    """Only load members of closed inventories. Retain observed paths even for decoys."""
    path = absolute(path)
    roots = {root: state["source"]["files"]}
    if scope["package"]:
        roots[Path(scope["package"])] = state["package"]
    roots.update({Path(key): value for key, value in state["inputs"].items()})
    for base, files in roots.items():
        if path.is_relative_to(base):
            name = "" if path == base else path.relative_to(base).as_posix()
            require(name in files and "sha256" in files[name], "No reviewed file at this entry.")
            record = files[name]
            actual, data = content(path, keep=keep)
            require(
                actual == record["sha256"] and tree(path)[""] == record,
                "Loaded bytes differ from the frozen input.",
            )
            return {"path": str(path), "sha256": actual}, data
    raise ValueError("Outside the approved source, package and inputs.")


def compare(root, scope, state, check, claim, a):
    approved = [resolve(root, scope, item) for item in (check["target"], *check["dependencies"])]
    paths = [Path(a.entry) if a.entry else approved[0]]
    paths.extend(map(Path, a.dependency) if a.dependency else approved[1:])
    require(len(paths) == len(approved), "Missing effective runtime dependencies.")
    method = check["method"]
    loaded, blobs = zip(*(pinned(root, scope, state, p, method == "json") for p in paths))
    expected, reference = content(Path(claim["expectation"]), keep=method == "json")
    require(expected == state["references"][claim["expectation"]]["sha256"], "Expectation drift.")
    if method == "bytes":
        require(len(paths) == 1, "Use bytes for one public file only.")
        observed = loaded[0]["sha256"]
    elif method == "json":
        # Interpret only pinned data. With a dependency the entry is its public lookup key.
        value = decode(blobs[0])
        if len(blobs) == 2:
            require(type(value) is str, "Use a JSON string to select a key.")
            value = decode(blobs[1])[value]
        observed = digest(value)
        expected = digest(decode(reference))
    else:
        raise ValueError("External check needs an independent measurement.")
    matched = observed == expected
    result = "pass" if matched else "fail"
    return {
        "loaded": list(loaded),
        "observed": observed,
        "expected": expected,
        "matched": matched,
        "result": result if paths == approved else "inapplicable",
    }


def increment(s, before):
    """Only material edits count. A timestamp, a restage or a new test is not a new behavior."""
    area = s["repair"] if s["phase"] == "repair" else s["scope"]
    edits = {}
    for path in set(area["changes"]) - s["proposal"]["new_tests"].keys():
        zone, _, name = path.partition("/")
        files = before["source"]["files"] if zone == "source" else before.get("package", {})
        item = files.get(name, {})
        edits[path] = [item.get("sha256"), item.get("mode")]
    return digest(edits)


def check_sequence(root, s, a, before, prior, row):
    """Keep the first red and every green. Never rerun an unchanged or failed candidate."""
    earlier = [r for r in prior if r["check"] == a.check and r["stage"] == a.stage]
    if s["phase"] == "review":
        require(not earlier, "This check already ran. Do not repeat it.")
        return
    row["increment"] = increment(s, before)
    if a.stage == "candidate" and not earlier:
        return
    changes = differences(s["baseline"], before)
    tests = s["proposal"]["new_tests"]
    allowed = s["repair"] if s["phase"] == "repair" else s["scope"]
    require(set(changes) <= set(allowed["changes"]), "Outside the approved increment.")
    for path in set(changes) & tests.keys():
        require(
            before["source"]["files"].get(path[7:], {}).get("sha256")
            == s["anchors"]["references"][tests[path]]["sha256"],
            "New test differs from the approved case.",
        )
    baselines = {
        r["check"] for r in prior if r["stage"] == "baseline" and r["result"] in ("fail", "pass")
    }
    greens = [
        r
        for r in prior
        if r["stage"] == "candidate"
        and r["result"] == "pass"
        and r["check"] in baselines
        and r.get("increment") == row["increment"]
        and r["check"] != a.check
    ]
    if a.stage == "baseline":
        require(not earlier, "The original baseline is immutable.")
        if set(changes) - tests.keys():
            require(greens, "Finish the prior approved increment before the next baseline.")
        row.update(
            baseline=digest(s["baseline"]), verified_cases=sorted(set(changes) & tests.keys())
        )
    else:
        require(
            all(r["result"] == "pass" and r.get("increment") != row["increment"] for r in earlier)
            and any(
                r["subject"] == row["subject"] and r["start"] > earlier[-1]["start"] for r in greens
            ),
            "Revalidate a passing check only after another approved increment passes.",
        )
        row["revalidates"] = earlier[-1]["invocation"]
    if greens:
        require(not staged_issue(root, before["source"]), "Reconcile the staged increment first.")
        row["checkpoint"] = greens[-1]["invocation"]


def observe(root, s, job, a, prior):
    spec = s["proposal"]
    check = lookup(spec["checks"], a.check)
    claim = lookup(spec["claims"], check["claim"])
    boundary = s["scope"]
    frozen = anchors(root, boundary, spec)
    require(frozen == s["anchors"], "Inputs or procedure changed. Hold for design QA.")
    before = subjects(root, boundary, planned=a.stage == "baseline")
    if a.stage == "baseline":
        require(s["phase"] in ("build", "repair", "owner-build"), "Unexpected baseline.")
    if s["phase"] == "review":
        require(
            before == s.get("candidate", s["baseline"]), "The candidate changed. Hold for review."
        )
    runner = runtime()
    binding = digest(before)
    row = {
        "invocation": token(),
        "assignment": job["assignment"],
        "reviewer": job["worker"],
        "revision": s["revision"],
        "subject": binding,
        "stage": a.stage,
        "check": a.check,
        "claim": claim["id"],
        "procedure": digest([check, frozen["references"][check["procedure"]]]),
        "inputs": digest(frozen["inputs"]),
        "cwd": str(Path.cwd()),
        "runner": runner,
        "start": now(),
    }
    check_sequence(root, s, a, before, prior, row)
    state = {**before, **frozen}
    if check["method"] == "external":
        row.update(external(root, boundary, state, check, claim, job["assignment"], a))
    else:
        require(not a.record, "A record cannot replace the trusted measurement.")
        row.update(compare(root, boundary, state, check, claim, a))
    require(
        subjects(root, boundary, planned=a.stage == "baseline") == before
        and anchors(root, boundary, spec) == frozen
        and runtime() == runner,
        "The check boundary changed. Reconcile it before relying on results.",
    )
    return row


def external(root, scope, state, check, claim, assignment, a):
    """Consume an already-run, reproducible measurement. Never execute its argv."""
    require(a.record and not (a.entry or a.dependency), "Supply one external invocation record.")
    record = absolute(a.record)
    folder = record.parent
    require(
        folder != Path(scope["scratch"]) and folder.is_relative_to(scope["scratch"]),
        "Use a fresh isolated subdirectory of scratch.",
    )
    inventory = tree(folder)
    data = document(record)
    fields(
        data, "assignment", "stage", "check", "argv", "cwd", "exit", "loaded", "stdout", "stderr"
    )
    require(
        data["assignment"] == assignment and data["stage"] == a.stage and data["check"] == a.check,
        "External evidence belongs to a different check or attempt.",
    )
    procedure = document(check["procedure"])
    exe = str(absolute(procedure["executable"]))
    origin = [resolve(root, scope, item) for item in (check["target"], *check["dependencies"])]
    captures = [folder / "entry", *(folder / f"dependency-{i}" for i in range(len(origin) - 1))]
    expected = [pinned(root, scope, state, p, False)[0] for p in origin]
    require(
        type(data["exit"]) is int
        and data["cwd"] == str(folder)
        and data["loaded"] == list(map(str, captures)),
        "Missing actual loaded inputs or working directory.",
    )
    names = ["@entry", *(f"@dependency-{i}" for i in range(len(origin) - 1))]
    values = dict(zip(names, map(str, captures), strict=True))
    argv = [exe, *(values.get(v, v) for v in procedure["arguments"])]
    require(data["argv"] == argv, "Invocation differs from the reviewed procedure.")
    require(
        record.name == "execution.json"
        and data["stdout"] == str(folder / "out")
        and data["stderr"] == str(folder / "err"),
        "Unresolved execution outputs.",
    )
    required = {"", "execution.json", "out", "err", *(p.name for p in captures)}
    if procedure["stdin"] is not None:
        required.add("in")
        require(
            inventory["in"]["sha256"] == state["inputs"][procedure["stdin"]][""]["sha256"],
            "Different effective input.",
        )
    require(
        set(inventory) == required and tree(folder) == inventory,
        "Unexpected or changing execution files.",
    )
    actual = [{"path": str(p), "sha256": inventory[p.name]["sha256"]} for p in captures]
    applicable = all(a["sha256"] == b["sha256"] for a, b in zip(actual, expected, strict=True))
    output = inventory["out"]["sha256"]
    oracle = state["references"][claim["expectation"]]["sha256"]
    verdict = "pass" if output == oracle else "fail"
    if data["exit"] != 0:
        verdict = "error"
    return {
        "loaded": actual,
        "origin": expected,
        "executable": exe,
        "argv": argv,
        "cwd": str(folder),
        "observed": output,
        "expected": oracle,
        "matched": output == oracle,
        "capture": inventory,
        "result": verdict if applicable else "inapplicable",
        "basis": "External observation requires an independent reproducible review.",
    }


def validate_evidence(rows):
    runner = runtime()
    for row in rows:
        require(row["runner"] == runner, "Observation runner changed. Return to design.")
        if "capture" in row:
            require(tree(row["cwd"]) == row["capture"], "External execution evidence changed.")
