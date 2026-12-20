"""Calibration and replay are prerequisites for a scoped conclusion."""

import secrets
import time

from .evidence import Gap, compare, digest, exit_code, require, same
from .registry import KIT, approved, key, utc

ERRORS = (OSError, ValueError, RuntimeError, UnicodeError, TypeError, KeyError, OverflowError)


def reason(error):
    if isinstance(error, Gap):
        return str(error)
    if isinstance(error, FileNotFoundError):
        return "Required project, profile, driver or dependency file is missing."
    return f"Evidence unavailable ({type(error).__name__})."


def calibrate(claim, good, faulty):
    require(good["outcome"] == "TESTED" and not good["missing"], "Healthy control failed.")
    require(
        faulty["outcome"] == "VIOLATION" and not faulty["missing"], "Planted fault escaped detection."
    )
    sign = {w["id"]: w["observed"] for w in faulty["witnesses"]}
    require(same(sign, claim.data["faults"]), "Fault failed in the wrong way or on the wrong input.")
    return {"outcome": "TESTED", "distinguishing_probes": list(sign)}


def replay(snap, specimen, runner, record, artifact_dir=None):
    claim = snap.claim
    rows = []
    for _ in range(2):
        request = dict(run=secrets.token_hex(16), probes=claim.probes)
        code = digest(request)
        audit = dict(id=request["run"], input_sha256=code)
        record.setdefault("attempts", []).append(audit)
        payload, metrics = runner(snap, specimen, request, artifact_dir)
        require(digest(request) == code, "Driver mutated the request.")
        audit.update(metrics)
        result = claim.observations(payload, request["run"])
        audit["values"] = result
        rows.append(result)
    require(record["attempts"][0]["id"] != record["attempts"][1]["id"], "Reused replay identity.")
    record.update(compare(claim, *rows))
    require(not record["missing"], "Incomplete replay coverage.")
    return record


def check(root, feature, kit=KIT, *, runner=None, save=True):
    from .drivers import invoke, versions
    from .history import persist, start

    if runner is None:
        runner = invoke
    began = time.monotonic()
    report = dict(
        format="riptide-check/3",
        utc=utc(),
        feature=feature,
        outcome="INCONCLUSIVE",
        attempts={},
        calibration={"outcome": "UNTESTED"},
        agent_tokens=0,
    )
    working = None
    try:
        snap, identity = approved(root, feature, kit)
        report.update(
            project=key(snap.root),
            identity=identity,
            rule=snap.pins["rule"],
            driver=snap.driver["kind"],
            domain=snap.claim.data["domain"],
            exclusions=snap.claim.data["exclusions"],
            standards=snap.claim.data["standards"],
            claim=snap.claim.data,
            tools=versions(snap),
        )
        report["workload"] = digest([identity["identity"], report["tools"]])
        if save:
            working = start(kit, report["project"], feature)

        def run(which):
            row = report["attempts"][which] = dict(outcome="INCONCLUSIVE")
            try:
                return replay(snap, snap.driver["specimens"][which], runner, row, working)
            except ERRORS as error:
                row["reason"] = reason(error)
                return row

        a, b = run("good"), run("faulty")
        report["calibration"] = calibrate(snap.claim, a, b)
        fresh, again = approved(root, feature, kit)
        require(same(identity, again), "Inputs changed during calibration.")
        subject = run("subject")
        current, again = approved(root, feature, kit)
        require(same(identity, again), "Inputs changed during verification.")
        require(not subject.get("missing"), "Incomplete subject coverage.")
        require(same(report["tools"], versions(current)), "A runtime changed during verification.")
        report["outcome"] = subject["outcome"]
        report["witnesses"] = subject.get("witnesses", [])
        if "reason" in subject:
            report["reason"] = subject["reason"]
    except ERRORS as error:
        report.update(outcome="INCONCLUSIVE", reason=reason(error))
        if "subject" in report["attempts"]:
            report["attempts"]["subject"]["outcome"] = "INCONCLUSIVE"
        elif report["attempts"]:
            report["calibration"] = {"outcome": "INCONCLUSIVE", "reason": reason(error)}
            report["attempts"]["subject"] = {"outcome": "UNTESTED"}
    report["elapsed_ms"] = round((time.monotonic() - began) * 1000, 3)
    report["exit_code"] = exit_code(report["outcome"])
    if save:
        try:
            if working is None:
                working = start(kit, key(root), feature)
            persist(working, report)
        except ERRORS as exc:
            report.update(
                outcome="INCONCLUSIVE", reason="Could not retain evidence. " + reason(exc), exit_code=2
            )
    return report
