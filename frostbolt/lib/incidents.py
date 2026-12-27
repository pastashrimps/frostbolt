"""Host operation reports. Guidance only, never a scheduler or an automatic retry."""

from checkout import require
from contract import clip, digest, name

KINDS = ("optional", "required", "read", "verifier", "permission", "policy", "product", "wait")
HALT = ("verifier", "permission", "policy", "product")


def health(s):
    out = {"optional": [], "blocking": [], "product": [], "required": [], "read": []}
    for item in s.get("incidents", {}).values():
        if item["active"]:
            kind = item["kind"]
            channel = "blocking" if kind in ("verifier", "permission", "policy") else kind
            if channel in out:
                out[channel].append(item["operation"])
    job = s.get("job") or {}
    if s["phase"] == "recovery" or s.get("invalid") or job.get("state") == "uncertain":
        state = "RECOVERY_REQUIRED"
    elif job.get("state") == "interrupted":
        state = "INTERRUPTED"
    elif out["blocking"]:
        state = "BLOCKED"
    elif out["optional"] or out["required"] or out["read"]:
        state = "DEGRADED"
    else:
        state = "HEALTHY"
    return dict(out, state=state)


def blocked(s):
    state = health(s)
    return state["blocking"] + state["product"]


def report(s, a):
    operation, cause, kind, event = name(a.operation), name(a.cause), a.kind, a.event
    note = clip(a.note)
    record = {
        "operation": operation,
        "cause": cause,
        "kind": kind,
        "event": event,
        "notice": False,
        "retry": False,
        "probe": False,
        "recovered": False,
        "halt": False,
    }
    if kind == "wait":
        require(event in ("completed", "interrupted"), "Specify the wait outcome.")
        counts = s.setdefault(
            "waits", {"completed": 0, "interrupted": 0, "measured": 0, "total_ms": 0}
        )
        counts[event] += 1
        if event == "completed" and a.duration_ms is not None:
            require(a.duration_ms >= 0, "Expected a nonnegative observed duration.")
            counts["measured"] += 1
            counts["total_ms"] += a.duration_ms
        return dict(record, waits=counts)
    key = digest([operation, cause])
    current = s.setdefault("incidents", {}).setdefault(
        key, {"operation": operation, "kind": kind, "periods": 0, "active": False}
    )
    require(current["kind"] == kind, "Never relabel a reported failure.")
    if event == "failed":
        first = not current["active"]
        if first:
            current.update(active=True, count=0, periods=current["periods"] + 1, probes=[])
        current["count"] += 1
        record.update(
            notice=first,
            retry=kind == "read" and first,
            halt=kind in HALT,
            follow_host=kind == "required",
        )
    elif event == "changed":
        require(current["active"] and kind == "optional", "Probe only an active optional incident.")
        if digest(note) not in current["probes"]:
            current["probes"].append(digest(note))
            record.update(probe=True)
    elif event == "recovered":
        require(
            current["active"] and kind not in ("permission", "policy", "product"),
            "Require actual recovery. Product findings and boundaries must be preserved.",
        )
        current.update(active=False)
        record.update(recovered=True)
    else:
        raise ValueError("Use the corresponding operation outcome.")
    return dict(record, period=current["periods"], count=current["count"], reference=digest(note))
