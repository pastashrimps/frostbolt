"""One entry point collects fresh evidence, compares it and seals the decision."""

from datetime import datetime, timezone
import secrets
import subprocess
import time

from engine.evidence import digest, exit_code, require, same
from engine.gate import ERRORS, check, reason
from engine.history import audit, persist
from engine.registry import KIT, key, read_index, safe, utc
from . import isolation, native, procedure
from .judge import checker_record, decide, validate_native

BLOCKERS = (*ERRORS, subprocess.SubprocessError, AttributeError, IndexError)


def start(project, feature):
    store = safe(KIT, f"evidence/{project}/{feature}", directory=True, create=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    folder = store / (stamp + "-" + secrets.token_hex(8))
    folder.mkdir(mode=0o700)
    return folder


def ensure_current(root, feature, plan):
    again = procedure.snapshot(root, feature)
    require(again.current == plan.current, "Revision, procedure or authority changed during review.")


def collect(root, feature, folder, data):
    def step(name, state):
        data["steps"].append(dict(step=name, state=state))

    known = feature in read_index(root)
    step("scope", "matched" if known else "unmatched")
    dest = KIT / "procedures" / data["project"] / feature
    if not dest.exists() and not dest.is_symlink():
        data.update(
            outcome="UNTESTED",
            reason="No reviewed native procedure. Run trusted tests and keep this claim open.",
        )
        return
    plan = procedure.snapshot(root, feature)
    claim = plan.claim
    require(bool(claim) == known, "Scope changed while selecting the procedure.")
    data.update(
        revision=plan.revision,
        commit=plan.commit,
        procedure=plan.approval,
        binding=plan.current,
        identity=plan.identity,
        suite={
            k: plan.spec[k]
            for k in ("format", "min_passed", "min_total", "max_skipped", "version")
            if k in plan.spec
        },
    )
    step("guide", "approved" if claim else "native-only")
    required = len(claim.claim.probes) if claim else 0
    data["coverage"]["required"] = required
    if claim:
        rule = claim.claim.data
        data.update(
            rule=rule["requirement"]["id"],
            domain=rule["domain"]["limits"],
            exclusions=rule["exclusions"],
            standards=rule["standards"],
            claim_sha256=digest(rule),
        )
    guard = isolation.Guard(root, feature, plan, data)
    try:
        result = native.execute(root, plan.spec, folder)
        validate_native(folder, plan.spec, result)
    except BLOCKERS as exc:
        result = dict(outcome="INCONCLUSIVE", reason=reason(exc))
    data["native"] = result
    step("native", result["outcome"])
    guard.stable()
    ensure_current(root, feature, plan)
    child = None
    if claim:
        report = check(root, feature, runner=guard.run)
        link = {k: report[k] for k in ("receipt", "seal_sha256", "outcome")}
        data["check"] = link
        child = checker_record(data["project"], feature, link)
        require(
            same(report, dict(child, seal_sha256=link["seal_sha256"]))
            and same(plan.identity, child["identity"])
            and same(claim.claim.data, child["claim"]),
            "Checker belongs to another review.",
        )
        data["controls"] = child["calibration"]["outcome"]
        guard.stable()
        ensure_current(root, feature, plan)
    step("check", child["outcome"] if child else "UNTESTED")
    data.update(decide(result, child, required))


def review(root, feature):
    began = time.monotonic()
    project = key(root)
    folder = start(project, feature)
    result = dict(
        format="iceblock-review/1",
        project=project,
        feature=feature,
        run=folder.name,
        utc=utc(),
        complete=False,
        outcome="INCONCLUSIVE",
        controls="UNTESTED",
        coverage=dict(required=0, observed=0, replays=0),
        native=dict(outcome="UNTESTED"),
        steps=[],
        witnesses=[],
    )
    try:
        with isolation.exclusive(root):
            collect(root, feature, folder, result)
    except BLOCKERS as exc:
        result.update(outcome="INCONCLUSIVE", complete=False, interrupted=True, reason=reason(exc))
    result["steps"].append(dict(step="decision", state=result["outcome"]))
    result.update(
        exit_code=exit_code(result["outcome"]), elapsed_ms=round((time.monotonic() - began) * 1000, 3)
    )
    persist(folder, result)
    raw, seal = audit(folder)
    require(same(dict(raw, seal_sha256=seal), result), "Stored evidence did not match.")
    return result
