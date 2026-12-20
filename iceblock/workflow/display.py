"""Three disclosure levels. An old result is never promoted to cover a new revision."""

import re

from engine.evidence import digest, encode, exit_code, require, same
from engine.history import audit
from engine.registry import KIT, key, read, safe
from . import isolation, procedure
from .judge import checker_record, decide, validate_native
from .native import LIMIT
from .review import BLOCKERS

RUN = r"[0-9]{8}T[0-9]{6}\.[0-9]{6}Z-[0-9a-f]{16}"


def recheck(row, folder):
    native = row["native"]
    if native["outcome"] == "TESTED":
        validate_native(folder, row["suite"], native)
    child = None
    if "check" in row:
        child = checker_record(row["project"], row["feature"], row["check"])
        require(
            same(child["identity"], row["identity"]) and digest(child["claim"]) == row["claim_sha256"],
            "Wrong feature evidence.",
        )
    if row.get("interrupted"):
        require(
            row["outcome"] == "INCONCLUSIVE" and not row["complete"] and not row["witnesses"],
            "An interrupted review cannot reach a verdict.",
        )
        return child
    if child or row["complete"] or row["outcome"] in ("TESTED", "VIOLATION", "VERIFIED"):
        require(child is not None, "Missing required feature evidence.")
        rule = child["claim"]
        recalculated = decide(native, child, len(rule["examples"]))
        require(
            all(same(value, row[k]) for k, value in recalculated.items()),
            "Stored decision cannot be reproduced.",
        )
        expected = [
            ("scope", "matched"),
            ("guide", "approved"),
            ("native", native["outcome"]),
            ("check", child["outcome"]),
            ("decision", row["outcome"]),
        ]
        require(
            same(row["steps"], [dict(step=k, state=v) for k, v in expected]),
            "A mandatory phase was skipped.",
        )
        require(
            same(row["exclusions"], rule["exclusions"])
            and same(row["standards"], rule["standards"])
            and row["rule"] == rule["requirement"]["id"],
            "Stored scope mismatch.",
        )
    return child


def retrieve(root, feature, run, seal, *, full=False):
    require(re.fullmatch(RUN, run), "Invalid run identifier.")
    project = key(root)
    folder = safe(KIT, f"evidence/{project}/{feature}/{run}", directory=True)
    row, stored = audit(folder)
    require(seal == stored, "Seal does not match the requested record.")
    require(
        row["format"] == "iceblock-review/1"
        and row["project"] == project
        and row["feature"] == feature
        and row["run"] == run
        and row["exit_code"] == exit_code(row["outcome"]),
        "Evidence belongs to a different request.",
    )
    child = recheck(row, folder)
    row["seal_sha256"] = stored
    result = summary(row)
    current = None
    if "binding" in row:
        try:
            plan = procedure.snapshot(root, feature)
            current = plan.current == row["binding"] and not isolation.incident(root)
            if current and child:
                require(
                    same(child["identity"], plan.identity)
                    and same(child["claim"], plan.claim.claim.data)
                    and all(same(plan.spec[k], v) for k, v in row["suite"].items())
                    and plan.approval == row["procedure"],
                    "Claims, inputs or procedure no longer match.",
                )
        except BLOCKERS:
            current = False
    if current is False and not row.get("interrupted"):
        result.update(
            outcome="INCONCLUSIVE",
            complete=False,
            historical_outcome=row["outcome"],
            reason="Historical record only. Binding changed or could not be checked. Run a fresh review.",
        )
    result.update(current=current)
    if full:
        logs = {}
        for name in ("stdout", "stderr"):
            path = folder / ("native." + name)
            logs[name] = (
                read(folder, path.name, LIMIT).decode("utf-8", "replace") if path.exists() else ""
            )
        result.update(review=row, checker=child, native_logs=logs)
    return result


def summary(row):
    out = {
        k: row[k]
        for k in (
            "outcome",
            "complete",
            "feature",
            "run",
            "seal_sha256",
            "receipt",
            "coverage",
            "controls",
            "reason",
        )
    }
    out["project"] = row["project"]
    out["revision"] = row.get("revision", row.get("binding"))
    if row.get("commit"):
        out["commit"] = row["commit"]
    out["native"] = {
        k: row["native"][k] for k in ("outcome", "passed", "skipped", "reason") if k in row["native"]
    }
    truncate = []
    for k, limit in (("rule", 96), ("domain", 256), ("exclusions", 400), ("standards", 384)):
        if k in row:
            if len(encode(row[k])) <= limit:
                out[k] = row[k]
            else:
                truncate.append(k)
                if type(row[k]) is list:
                    out[k + "_count"] = len(row[k])
    if row["witnesses"]:
        out["witnesses_count"] = len(row["witnesses"])
        w = row["witnesses"][0]
        if len(encode(w)) <= 768:
            out["witness"] = w
        else:
            out["witness_id"] = w["id"]
            truncate.append("witness")
        if len(row["witnesses"]) > 1:
            truncate.append("other_witnesses")
    if truncate:
        out["truncated"] = truncate
    return out


def brief(result):
    if "run" not in result:
        return result["outcome"] + "  " + result["reason"]
    native, coverage = result["native"], result["coverage"]
    status = result["outcome"] + ("  incomplete" if not result["complete"] else "")
    tag = (result.get("revision") or "unknown")[:12]
    lines = [f"{status}  {result['feature']}  revision {tag}"]
    if "historical_outcome" in result:
        lines.append(result["reason"])
    else:
        suite = (
            f"{native['passed']} passed, {native['skipped']} skipped"
            if "passed" in native
            else native["outcome"]
        )
        lines.append(
            f"Native {suite} | examples {coverage['observed']}/{coverage['required']} | "
            f"controls {result['controls']} | replay {coverage['replays']}/2"
        )
        if result["outcome"] != "TESTED":
            lines.append(result["reason"])
        if native.get("reason") and native["reason"] != result["reason"]:
            lines.append(native["reason"])
        if "witness" in result:
            lines.append(encode(result["witness"]).decode("utf-8"))
        if "truncated" in result:
            lines.append("See full evidence for " + ", ".join(result["truncated"]) + ".")
    lines += ["Run " + result["run"], "Seal " + result["seal_sha256"]]
    return "\n".join(lines)
