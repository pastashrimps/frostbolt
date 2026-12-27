"""On-demand coordinator guidance. No timers, background jobs, host logs or network."""

import json

from checkout import require
from contract import compact, digest, name, now

# Copyable text must be application-controlled. Even a task's goal can contain
# arbitrary instructions. The successor reads it as data from the matching kit.
DIRECTIONS = {
    "review": "Continue with one fresh, independent read-only QA review of this exact candidate. Bring the findings back to me.",
    "research": "Continue the read-only research and independent design review. Bring the plan back to me.",
    "design": "Continue the independent design review of the frozen proposal. Bring the plan and challenge back to me.",
    "catchup": "Recover only missing facts and explain the next read-only step. Hold any new work for my decision.",
    "diagnose": "Show me the pending investigation request and ask for its scope before running it.",
    "build": "Show the proposal and ask for new direction. Do not carry over edit permission.",
    "repair": "Show the outstanding findings and ask for new direction. Do not carry over repair permission.",
}
GATES = ("question", "decision", "findings", "objection", "approval")
RECOVERY = ("diagnose", "build", "repair")


def budget(a):
    """Optional estimates from an observed window, never inferred from elapsed time."""
    used, window, forecast = a.used, a.window, a.forecast
    require((used is None) == (window is None), "Supply both occupied tokens and window size.")
    require(forecast is None or forecast >= 0, "Expected a nonnegative next-phase forecast.")
    band, remaining, reason = "unknown", None, None
    if window is not None:
        require(0 <= used <= window and window > 0, "Invalid context measurement.")
        remaining = window - used
        thresholds = ((85, "high"), (75, "handoff"), (65, "prepare"), (50, "watch"), (0, "healthy"))
        band = next(label for limit, label in thresholds if used * 100 >= window * limit)
        if forecast is not None and forecast > remaining:
            reason = "next_phase_exceeds_remaining"
        elif band in ("high", "handoff"):
            reason = "measured_pressure"
    if a.pressure:
        reason = "reported_pressure"
    return {
        "used": used,
        "window": window,
        "remaining": remaining,
        "forecast": forecast,
        "band": band,
        "recommend": bool(reason),
        "reason": reason,
    }


def checkpoint(db, s):
    """A public reference to this boundary. Only the owner can request a transfer."""
    row = db.execute(
        "SELECT MAX(rowid) FROM events WHERE id=? AND kind != 'usage'", (s["id"],)
    ).fetchone()[0]
    return digest(
        [
            s["id"],
            s["generation"],
            s["round"],
            s["phase"],
            s["snapshot"],
            s.get("revision"),
            s.get("candidate_id"),
            row,
        ]
    )


def obstacle(s, busy):
    if s["job"] or busy:
        return "Wait for the worker to finish or reconcile its confirmed stop."
    if s["phase"] not in (*DIRECTIONS, *GATES):
        return "No transferable boundary. Resolve any hold or pending owner work here."
    if s.get("invalid") or s.get("recovery_only") or s.get("reconciling"):
        return "Resolve the outstanding evidence or recovery issue here."
    return None


def invitation(s, a, mode, reason=None, reference=None):
    result = {
        "id": s["id"],
        "generation": s["generation"],
        "coordinator": mode,
        "eligible": not reason,
        "reason": reason,
        "prompt": None,
        "budget": budget(a),
    }
    if reason:
        return result
    direction = DIRECTIONS.get(
        s["phase"],
        "Show the pending decision and evidence. Wait for my answer without repeating completed work.",
    )
    result.update(
        checkpoint=reference,
        prompt=(
            f"Use $frostbolt in this checkout. I authorize a coordinator handoff for task {s['id']}, "
            f"generation {s['generation']}, checkpoint {reference}. "
            "Verify the checkout, scope and evidence first. Stop on a mismatch. "
            f"{direction} No edits, fixes, installation or release."
        ),
    )
    return result


COUNTS = ("input", "cached", "output", "status_output")


def concise(response):
    """Never abbreviate a decision, blocker, contradiction or incomplete launch."""
    if response.get("coordinator") == "wait" and response["health"]["state"] == "HEALTHY":
        keep = (
            "id",
            "generation",
            "phase",
            "assignment",
            "worker",
            "state",
            "coordinator",
            "wake_on",
            "next",
        )
    elif response.get("invocation") and response["result"] == "pass":
        keep = ("invocation", "check", "stage", "result", "subject", "revalidates")
    else:
        return response
    return {key: response[key] for key in keep if key in response}


def samples(db, sid):
    rows = db.execute("SELECT data FROM events WHERE id=? AND kind='usage' ORDER BY rowid", (sid,))
    for (value,) in rows:
        yield json.loads(value)


def measure(db, s, a):
    """One optional, non-overlapping numeric delta per source sample, with replay protection."""
    amounts = {key: getattr(a, key) for key in COUNTS if getattr(a, key) is not None}
    require(amounts and all(0 <= n < 2**63 for n in amounts.values()), "Invalid token counts.")
    for subset, total in (("cached", "input"), ("status_output", "output")):
        require(
            subset not in amounts or amounts[subset] <= amounts.get(total, -1),
            f"{subset} must be a subset of reported {total}.",
        )
    role = "coordinator"
    if a.assignment is not None:
        row = db.execute(
            "SELECT role FROM workers WHERE id=? AND assignment=?", (s["id"], a.assignment)
        ).fetchone()
        require(row, "Supply an actual worker assignment from this task.")
        role = row[0]
    event = {
        "sample": digest(name(a.sample)),
        "role": role,
        "assignment": a.assignment,
        "generation": s["generation"],
        "counts": amounts,
    }
    for prior in samples(db, s["id"]):
        if prior["sample"] == event["sample"]:
            require(prior == event, "Conflicting usage sample. Do not double count.")
            return {"recorded": False, "duplicate": True}
    db.execute("INSERT INTO events VALUES(?,?,?,?)", (s["id"], now(), "usage", compact(event)))
    return {"recorded": True, "duplicate": False}


def usage(db, s):
    roles = {}
    for event in samples(db, s["id"]):
        row = roles.setdefault(
            event["role"], {"samples": 0, "coverage": {}, **dict.fromkeys(COUNTS)}
        )
        row["samples"] += 1
        for key, n in event["counts"].items():
            row[key] = (row[key] or 0) + n
            row["coverage"][key] = row["coverage"].get(key, 0) + 1
    return {
        "roles": roles,
        "basis": "Reported deltas only. Missing values are unknown.",
        "waits": s.get("waits"),
        "scope": "task",
    }
