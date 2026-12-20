"""Reconstruct a finite result from the stored observations, separately from execution."""

from hashlib import sha256
import re

from engine.evidence import Claim, compare, digest, exit_code, fields, require, same
from engine.gate import calibrate
from engine.history import audit
from engine.registry import KIT, read, safe
from .native import LIMIT, counts


def checker_record(project, feature, link):
    path = link["receipt"]
    parts = path.split("/")
    require(
        len(parts) == 4
        and parts[:3] == ["runs", project, feature]
        and re.fullmatch(r"[0-9]{8}T[0-9]{6}\.[0-9]{6}Z-[a-f0-9]{10}", parts[-1]),
        "Checker receipt has a different scope.",
    )
    child = safe(KIT, path, directory=True)
    row, seal = audit(child)
    require(
        seal == link["seal_sha256"] and row["project"] == project and row["feature"] == feature,
        "Checker receipt does not match its parent.",
    )
    require(
        row["format"] == "riptide-check/3"
        and row["outcome"] == link["outcome"]
        and row["exit_code"] == exit_code(row["outcome"]),
        "Checker outcome disagrees with receipt.",
    )
    return row


def derive(row):
    claim = Claim(row["claim"])
    require(
        row["feature"] == claim.data["feature"]
        and row["rule"] == claim.data["requirement"]["id"]
        and same(row["exclusions"], claim.data["exclusions"])
        and same(row["standards"], claim.data["standards"]),
        "Checker scope disagrees with the rule.",
    )
    fields(row["attempts"], "good", "faulty", "subject")
    seen, results = set(), {}
    for name, record in row["attempts"].items():
        attempts = record["attempts"]
        require(type(attempts) is list and len(attempts) == 2, "Two fresh executions required.")
        values = []
        for item in attempts:
            uid = item["id"]
            require(
                re.fullmatch("[a-f0-9]{32}", uid) and uid not in seen and same(item["exit"], 0),
                "Duplicate or failed attempt.",
            )
            seen.add(uid)
            require(
                item["input_sha256"] == digest(dict(run=uid, probes=claim.probes)),
                "Checker requested different inputs.",
            )
            values.append(item["values"])
        expected = compare(claim, *values)
        require(all(same(v, record[k]) for k, v in expected.items()), "Observation summary mismatch.")
        results[name] = expected
    control = calibrate(claim, results["good"], results["faulty"])
    subject = results["subject"]
    require(
        same(row["calibration"], control)
        and row["outcome"] == subject["outcome"]
        and same(row["witnesses"], subject["witnesses"]),
        "Decision disagrees with observations.",
    )
    return subject, control


def validate_native(folder, spec, native):
    logs = []
    for name in ("stdout", "stderr"):
        path = folder / ("native." + name)
        raw = read(folder, path.name, LIMIT) if path.exists() or path.is_symlink() else b""
        require(native["logs"][name] == sha256(raw).hexdigest(), "Native evidence mismatch.")
        logs.append(raw)
    expected = counts(spec, *logs)
    require(
        same(native["exit"], 0) and all(same(native[k], v) for k, v in expected.items()),
        "Native summary disagrees with the logs.",
    )


def decide(native, child, required):
    coverage = dict(required=required, observed=0, replays=0)
    data = dict(
        outcome="INCONCLUSIVE", complete=False, coverage=coverage, controls="UNTESTED", witnesses=[]
    )
    native_ok = native["outcome"] == "TESTED"
    if child is None:
        data.update(
            outcome="UNTESTED" if native_ok else "INCONCLUSIVE",
            reason="No approved feature check. Native tests alone cannot settle this claim."
            if native_ok
            else native["reason"],
        )
        return data
    if child["outcome"] not in ("TESTED", "VIOLATION"):
        data.update(
            controls=child["calibration"]["outcome"],
            reason=child.get("reason", "Checker evidence incomplete."),
        )
        return data
    subject, control = derive(child)
    require(
        subject["obligations"] == required and subject["observed"] == required and required > 0,
        "Missing required examples.",
    )
    coverage.update(observed=required, replays=2)
    data.update(controls=control["outcome"], witnesses=subject["witnesses"], complete=native_ok)
    if subject["outcome"] == "VIOLATION":
        data.update(
            outcome="VIOLATION", reason="A reviewed example contradicted its expected value twice."
        )
    elif native_ok:
        data.update(outcome="TESTED", reason="All required examples agreed on two executions.")
    else:
        data.update(reason=native["reason"])
    return data
