"""State transitions and deliberately limited role, decision and handoff views."""

from pathlib import Path

import incidents
from checkout import require
from contract import digest, token
from evidence import gap
from quality import exception_for, repairs

HOME = Path(__file__).resolve().parents[1]
KIT = HOME.parent / "skills"
DB = HOME / "supervised-v6.sqlite3"
ROLES = {
    "catchup": ("altertime", "Recover missing factual source links only. No edits."),
    "research": (None, "Recommend a plan, independent examples, exclusions and checks. No edits."),
    "design": (None, "Reviewer A. Challenge the plan and name a wrong implementation. No edits."),
    "build": (
        "tdd",
        "Only the approved change. Preserve expectations and evidence. Stop on drift.",
    ),
    "review": (
        "iceblock",
        "Reviewer B. Separate specification and standards passes. No product edits.",
    ),
    "diagnose": ("diagnosing-bugs", "Investigate only the authorized symptom. No fixes."),
    "repair": ("tdd", "One correction against the reviewed case. Preserve failures and tests."),
}


WAIT = {
    "question": ["answer", "revise", "stop"],
    "decision": ["accept", "diagnose", "retest", "revise", "stop"],
    "approval": ["approve", "owner-build", "revise", "stop"],
    "objection": ["revise", "stop"],
    "hold": ["revise", "stop"],
    "findings": ["diagnose", "revise", "stop"],
}


def choices(s):
    if s["phase"] == "hold" and s.get("invalid", {}).get("retest"):
        return ["retest", "revise", "stop"]
    if s["phase"] in ("findings", "decision") and "review" in s and s["kind"] != "diagnose":
        return WAIT["decision"] + (["repair"] if repairs(s) else [])
    if s["phase"] == "approval" and s["kind"] == "plan":
        return ["accept-plan", "revise", "stop"]
    return WAIT[s["phase"]]


def move(s, phase):
    s.update(phase=phase, job=None, gate=token() if phase in WAIT else None)


def invalidate(s, reason):
    s["reason"] = reason
    if "candidate_id" in s:
        s["invalid"] = {
            "reason": reason,
            "candidate": s["candidate_id"],
            "retest": not s.get("redesign", False),
            "previous": s.get("risks"),
        }
        s["result"] = gap(reason)
        s.pop("risks", None)
    move(s, "hold")


def role(s):
    guide, duty = ROLES[s["phase"]]
    if s["phase"] == "build":
        spec = s["proposal"]
        claims = {c["id"]: c for c in spec["claims"]}
        if all(
            exception_for(spec, claims[c["claim"]], c, "build") == "untestable"
            for c in spec["checks"]
            if c["category"] == "behavior"
        ):
            return (
                None,
                "Use the approved manual alternatives. Preserve every other required check.",
            )
    if s["phase"] == "research" and s["unclear"]:
        return "grill-with-docs", "Resolve one consequential question at a time. " + duty
    return guide, duty


def first(s):
    return {"qa": "review", "diagnose": "diagnose"}.get(s["kind"], "research")


def job_for(s, auth):
    job = s["job"]
    require(
        job and job["ticket_hash"] == digest(auth.get("ticket")),
        "Missing, stale or foreign assignment.",
    )
    return job


def assignment(s, root):
    guide, duty = role(s)
    payload = {k: s[k] for k in ("goal", "round", "scope", "snapshot")}
    if s["phase"] in ("research", "design"):
        payload["facts"] = s["facts"]
    if "proposal" in s and s["phase"] not in ("catchup", "research"):
        spec = s["proposal"]
        location = spec["location"]
        payload.update(
            proposal={
                "path": location,
                "sha256": s["anchors"]["references"][location]["sha256"],
                "plan": spec["plan"],
                "claims": [c["id"] for c in spec["claims"]],
            }
        )
    for key in ("plan_sha256", "revision", "approval", "answer"):
        if key in s:
            payload[key] = s[key]
    if s["phase"] == "diagnose":
        payload.update(permission=s.get("permission", s["goal"]))
        if "result" in s:
            payload.update(result=s["result"])
    if s["phase"] == "repair":
        payload.update(regression=s["repair"])
        payload["scope"] = dict(payload["scope"], changes=s["repair"]["changes"])
        payload["approval"] = {
            "reference": s["repair"]["reference"],
            "changes": s["repair"]["changes"],
        }
    if "candidate_id" in s:
        payload["candidate"] = s["candidate_id"]
        payload["changes"] = s.get("build", {}).get("changes", [])
        payload["evidence"] = list(s.get("build", {}).get("evidence", {}))
    if guide:
        path = KIT / guide / "SKILL.md"
        require(path.is_file() and not path.is_symlink(), f"Missing selected guide {guide}.")
        payload["guide"] = str(path)
    return {"role": s["phase"], "duty": duty, "root": str(root), "skill": guide, "inputs": payload}


def status(s):
    view = {
        k: s[k] for k in ("id", "via", "kind", "generation", "round", "phase", "goal", "snapshot")
    }
    if "last_assignment" in s:
        view.update(last_assignment=s["last_assignment"])
    view.update(health=incidents.health(s))
    if "waits" in s:
        view.update(waits=s["waits"])
    if "invalid" in s:
        view.update(invalid=s["invalid"])
    if "result" in s and s["phase"] not in ("review", "repair"):
        view.update(result=s["result"], risks=s.get("risks"))
    if "candidate_id" in s:
        view.update(candidate=s["candidate_id"])
    if "build" in s:
        view.update(build=s["build"])
    if s.get("recovery_only") and s["phase"] == "recovery":
        view["recovery_only"] = True
        if s["job"]:
            view.update({k: s["job"][k] for k in ("assignment", "state", "worker")})
        view["next"] = "Reconcile the original worker and close this task. Project mode stays off."
    elif s["phase"] == "recovery" and not s["job"]:
        view.update(next="Await explicit new direction. Resume QA, diagnosis or fresh planning.")
    elif s["phase"] == "owner-build":
        view.update(
            submission=s["owner"]["assignment"],
            next="Await the owner's implementation and evidence.",
        )
    elif s["job"]:
        view.update({k: s["job"][k] for k in ("assignment", "state", "worker")})
        view.update(next="Wait for the worker or reconcile its status.")
    elif s["phase"] in ROLES:
        view.update(next="claim", skill=role(s)[0])
    elif s["phase"] in WAIT:
        view.update(choices=choices(s), next="Ask the owner and stop.")
        if s["phase"] in ("approval", "objection"):
            view.update(
                scope=s["scope"], plan=s["proposal"]["plan"], proposal=s["proposal"]["location"]
            )
        for key in (
            "reason",
            "question",
            "challenge",
            "counterexample",
            "plan_sha256",
            "revision",
            "diagnosis",
        ):
            if key in s:
                view[key] = s[key]
    else:
        view.update(next="Closed. No further work or release authorized.")
    job = s["job"] or {}
    if s["phase"] == "closed":
        mode = "done"
    elif s["phase"] == "recovery" or job.get("state") in ("uncertain", "interrupted"):
        mode = "reconcile" if job else "ask_owner"
    elif incidents.blocked(s) or job.get("drift"):
        mode = "hold"
        view["next"] = "Resolve the blocker or record a confirmed stop. Do not dispatch."
    elif job.get("state") == "reserved":
        mode = "attach"
        view["next"] = "Attach the actual host ID once. Reconcile a missing acknowledgement."
    elif job:
        mode = "wait"
        view["wake_on"] = ["completion", "blocker", "required_checkpoint", "owner", "agreed_limit"]
        view["next"] = "Wait for a meaningful event. No polling or progress-only work."
    elif s["phase"] in ROLES:
        mode = "dispatch"
    else:
        mode = "ask_owner"
    view["coordinator"] = mode
    return view


def handoff(s):
    summary = status(s)
    spec = s.get("proposal", {})
    pending = s["phase"] in ("review", "repair")
    observations = {} if pending else s.get("result", {}).get("claims", {})
    claims = {}
    for claim in spec.get("claims", []):
        key = claim["id"]
        row = observations.get(key, {})
        claims[key] = {
            "native": row.get("native", "pending"),
            "coverage": row.get("iceblock", {}).get("outcome", "pending"),
            "complete": row.get("complete", False),
        }
    sections = ("build",) if pending else ("build", "review")
    links = [path for key in sections for path in s.get(key, {}).get("evidence", {})]
    return {
        "id": s["id"],
        "generation": s["generation"],
        "goal": s["goal"],
        "phase": s["phase"],
        "revision": s.get("revision"),
        "inputs": s["scope"]["inputs"],
        "exceptions": s["scope"]["exceptions"],
        "policy": s["scope"]["policy"],
        "constraints": s["scope"]["constraints"],
        "protected": s["scope"]["protected"],
        "forbidden": s["scope"]["forbidden"],
        "package": s["scope"]["package"],
        "candidate": s.get("candidate_id"),
        "claims": claims,
        "evidence": links,
        "gaps": "pending" if pending else s.get("reason") or s.get("result", {}).get("overall"),
        "coordinator": summary["coordinator"],
        "health": summary["health"]["state"],
        "round": s["round"],
        "snapshot": s["snapshot"],
        "plan": spec.get("plan"),
        "proposal": spec.get("location"),
        "facts": [fact["path"] for fact in s.get("facts", [])],
        "choices": summary.get("choices", []),
        "next": summary["next"],
    }
