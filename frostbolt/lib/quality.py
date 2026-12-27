"""Reconcile reports with observations and independently enumerated candidate content."""

import json

from checkout import require
from contract import absolute, clip, digest, document, fields, items, relative
from evidence import audit
from inventory import READ_FAILURES, differences, tree
from observations import lookup, validate_evidence


def report(s, job, path):
    require(path, "Missing report. Supply an assignment-bound JSON record in scratch.")
    path = absolute(path)
    require(path.is_relative_to(s["scope"]["scratch"]), "Keep evidence inside declared scratch.")
    entry = tree(path)[""]
    doc = document(path)
    require(
        entry == tree(path)[""] and doc["assignment"] == job["assignment"],
        "Stale, foreign or changing report.",
    )
    items(doc["limits"])
    return doc, {str(path): entry}


def observations_for(db, assignment):
    rows = db.execute(
        "SELECT row FROM observations WHERE assignment=? ORDER BY rowid", (assignment,)
    )
    return [json.loads(r[0]) for r in rows]


def exception_for(spec, claim, check, stage):
    """A legacy exception covers only a single, unambiguous build behavior."""
    waiver = claim["alternative"]
    if not waiver or check["category"] != "behavior":
        return None
    if "check" in waiver:
        return (
            waiver["kind"] if (waiver["check"], waiver["stage"]) == (check["id"], stage) else None
        )
    same = [c for c in spec["checks"] if c["claim"] == claim["id"] and c["category"] == "behavior"]
    return waiver["kind"] if stage == "build" and len(same) == 1 else None


def measurements(db, s, job, doc, subject, *, build):
    observations = observations_for(db, job["assignment"])
    index = {(r["check"], r["stage"]): r for r in observations}
    current = digest(subject)
    original = digest(s["baseline"])
    checks = s["proposal"]["checks"]
    skipped = doc["skips"]
    require(
        type(skipped) is dict and set(skipped) <= {c["id"] for c in checks},
        "Explain only declared checks.",
    )
    failed, inherited, results = [], [], {}
    for check in checks:
        key = check["id"]
        claim = lookup(s["proposal"]["claims"], check["claim"])
        waiver = exception_for(s["proposal"], claim, check, "build" if build else "review")
        first = index.get((key, "baseline"))
        last = index.get((key, "candidate"))
        if key in skipped:
            clip(skipped[key])
            require(
                not first and not last and (not check["required"] or waiver == "untestable"),
                "Required check missing without a reviewed alternative.",
            )
            results[key] = "skipped"
            continue
        require(last and last["subject"] == current, f"Missing current evidence for {key}.")
        require(last["result"] in ("pass", "fail"), f"Inapplicable observation for {key}.")
        if build:
            require(
                first and first["baseline"] == original and first["start"] < last["start"],
                f"Missing baseline for {key}.",
            )
            require(first["result"] in ("pass", "fail"), f"Invalid baseline for {key}.")
            # A repair is tied to the independently observed failing case. Existing
            # checks (including a green smoke case) remain mandatory regression controls.
            if check["category"] == "behavior" and not waiver and s["phase"] != "repair":
                require(
                    first["result"] == "fail",
                    "Expected a behavioral mismatch before implementation.",
                )
            if (
                first["result"] == last["result"] == "fail"
                and first["observed"] == last["observed"]
            ):
                inherited.append(key)
        results[key] = last["result"]
        if last["result"] == "fail":
            failed.append(key)
    validate_evidence(observations)
    return {
        "failed": failed,
        "preexisting": inherited,
        "results": results,
        "skips": skipped,
        "limits": doc["limits"],
        "observations": [digest(o) for o in observations],
        "assignment": job["assignment"],
    }


def build_record(db, s, job, path, subject):
    doc, links = report(s, job, path)
    fields(doc, "assignment", "changes", "explanations", "limits", "skips")
    changes = differences(s["baseline"], subject)
    require(
        changes and sorted(items(doc["changes"], relative)) == changes,
        "The changed path list differs from the observed inventory.",
    )
    fields(doc["explanations"], *changes)
    for why in doc["explanations"].values():
        clip(why)
    summary = measurements(db, s, job, doc, subject, build=True)
    verification = [
        p
        for p in changes
        if p in s["proposal"]["new_tests"]
        or any(marker in p.lower() for marker in ("test", "fixture", "checker", "oracle"))
    ]
    return dict(summary, changes=changes, evidence=links, verification_paths=verification)


def candidate(s, state, build=None):
    s["candidate"] = state
    s["snapshot"] = digest(state["source"])
    s["candidate_id"] = digest({"revision": s["revision"], "subjects": state, "build": build})
    if build:
        s["build"] = build


def assess(s, review, expected):
    """Iceblock labels have only Iceblock's meaning. Native results remain independent."""
    claims, labels = {}, set()
    required_gap = False
    build = s.get("build", {})
    for claim in s["proposal"]["claims"]:
        key = claim["id"]
        checks = [c for c in s["proposal"]["checks"] if c["claim"] == key]
        native = "pass"
        for check in checks:
            name = check["id"]
            runs = [review["results"][name]]
            if build:
                runs.append(build["results"][name])
            if "fail" in runs:
                native = "fail"
            elif check["required"] and "skipped" in runs:
                required_gap = True
                if native != "fail":
                    native = "open"
        formal = expected[key]
        labels.add(formal["outcome"])
        claims[key] = {
            "native": native,
            "iceblock": formal,
            "complete": (native != "open" and formal["complete"]),
            "iceblock_scope": "checkout",
            "native_scope": sorted({c["target"].split("/")[0] for c in checks}),
            "checks": {c["id"]: review["results"][c["id"]] for c in checks},
        }
    if len(claims) == 1:
        result = dict(next(iter(expected.values())))
    else:
        result = {
            "outcome": next(
                k for k in ("VIOLATION", "INCONCLUSIVE", "UNTESTED", "TESTED") if k in labels
            ),
            "complete": all(v["complete"] for v in expected.values()),
        }
    violations = review["violations"]
    failed = bool(violations or build.get("failed") or review["failed"] or "VIOLATION" in labels)
    package = "none"
    if s["scope"]["package"]:
        covered = [
            c
            for c in s["proposal"]["checks"]
            if c["category"] == "behavior" and c["target"].split("/")[0] == "package"
        ]
        if not covered or any(review["results"][c["id"]] == "skipped" for c in covered):
            package = "unverified"
        elif all(c["method"] == "bytes" for c in covered):
            package = "content-only"
        else:
            package = "checked"
    open_checks = (
        required_gap
        or not result["complete"]
        or labels != {"TESTED"}
        or package in ("content-only", "unverified")
    )
    overall = "failed" if failed else "open" if open_checks else "clean"
    result.update(
        claims=claims,
        overall=overall,
        package=package,
        violations=violations,
        suggestions=review["suggestions"],
        skips=review["skips"],
        limits=review["limits"],
    )
    return result


def review_record(db, root, s, job, path):
    doc, links = report(s, job, path)
    fields(doc, "assignment", "specification", "standards", "limits", "skips", "receipts")
    checks = measurements(db, s, job, doc, s["candidate"], build=False)
    violations, suggestions = [], []
    for section in ("specification", "standards"):
        reading = doc[section]
        fields(reading, "summary", "violations", "suggestions")
        clip(reading["summary"])
        violations.extend(items(reading["violations"]))
        suggestions.extend(items(reading["suggestions"]))
    receipts = doc["receipts"]
    claims = s["proposal"]["claims"]
    require(
        type(receipts) is dict and set(receipts) == {c["id"] for c in claims if c["feature"]},
        "Supply a separate matching receipt for each mapped claim.",
    )
    formal = {}
    replayed = False
    for claim in claims:
        key = claim["id"]
        if key in receipts:
            fields(receipts[key], "run", "seal")
            require(receipts[key]["run"] and receipts[key]["seal"], "Missing receipt identity.")
        receipt = receipts.get(key, {})
        formal[key] = audit(
            root, claim["feature"], job["start"], receipt.get("run"), receipt.get("seal")
        )
        if receipt:
            run = receipt["run"]
            if db.execute("SELECT 1 FROM receipts WHERE run=?", (run,)).fetchone() or (
                "predates" in formal[key].get("reason", "")
            ):
                replayed = True
            elif formal[key].get("run"):
                db.execute("INSERT INTO receipts VALUES(?,?,?)", (run, job["assignment"], key))
    summary = dict(
        checks,
        evidence=links,
        replayed=replayed,
        violations=violations,
        suggestions=suggestions,
        attempt=job["assignment"],
        start=job["start"],
        receipts=receipts,
        formal=formal,
        candidate=s["candidate_id"],
    )
    s["review"] = summary
    s["result"] = assess(s, summary, formal)
    s["risks"] = digest([summary, s["result"]])


def validate_summary(db, summary):
    for path, entry in summary["evidence"].items():
        require(tree(path)[""] == entry, f"Evidence changed at {path}.")
    observed = observations_for(db, summary["assignment"])
    require(
        [digest(row) for row in observed] == summary["observations"],
        "Incomplete observation history.",
    )
    validate_evidence(observed)


def validate_repair(db, s):
    """The old subject may change. Its authorizing witness, reports and captures may not."""
    if "repair" not in s:
        return
    basis = s["repair_basis"]
    review = basis["review"]
    correction = s["repair"]
    verdict = review["formal"][correction["claim"]]
    require(
        basis["revision"] == s["revision"]
        and basis["candidate"] == review["candidate"]
        and basis["authorization"] == digest(correction)
        and verdict["outcome"] == "VIOLATION"
        and verdict["current"] is True
        and verdict["run"] == correction["run"]
        and (verdict.get("witness_id") or verdict.get("witness", {}).get("id"))
        == correction["case"]
        and verdict["evidence"],
        "The original witness does not support this correction.",
    )
    for result in review["formal"].values():
        for path, fingerprint in result.get("evidence", {}).items():
            require(digest(tree(path)) == fingerprint, "Original Iceblock evidence changed.")
    validate_summary(db, basis["build"])
    validate_summary(db, review)


def evidence_issue(db, s, job):
    """Check recorded observations before reading a possibly missing new report."""
    try:
        validate_repair(db, s)
        validate_evidence(observations_for(db, job["assignment"]))
    except READ_FAILURES as exc:
        return f"Recorded evidence unavailable or changed. {exc}"[:300]
    return None


def recheck(db, root, s):
    """Every relied-on claim, even an unmapped failure, has a current report and observations."""
    validate_repair(db, s)
    for section in ("build", "review"):
        summary = s.get(section)
        if not summary:
            continue
        if section == "review":
            require(summary["candidate"] == s["candidate_id"], "Review used another candidate.")
            for claim in s["proposal"]["claims"]:
                key = claim["id"]
                record = summary["receipts"].get(key, {})
                again = audit(
                    root, claim["feature"], summary["start"], record.get("run"), record.get("seal")
                )
                require(again == summary["formal"][key], f"Iceblock receipt drift for {key}.")
        validate_summary(db, summary)


def repairs(s):
    """Only a reviewed witness on a changed subject can support a single scoped repair."""
    if not s.get("approval") or s.get("repair") or s.get("invalid") or s["kind"] != "change":
        return {}
    changed = set(s.get("build", {}).get("changes", []))
    cases = {}
    for key, claim in s.get("result", {}).get("claims", {}).items():
        formal = claim["iceblock"]
        witness = formal.get("witness_id") or formal.get("witness", {}).get("id")
        if not (formal["outcome"] == "VIOLATION" and formal.get("current") and witness):
            continue
        paths = {
            c["target"]
            for c in s["proposal"]["checks"]
            if c["claim"] == key and c["category"] == "behavior"
        }
        sources = s["anchors"]["iceblock"]["sources"].get(formal["feature"], [])
        authorized = (changed & paths & set(sources)) - s["proposal"]["new_tests"].keys()
        if authorized:
            cases[key] = {"case": witness, "changes": sorted(authorized), "run": formal["run"]}
    return cases
