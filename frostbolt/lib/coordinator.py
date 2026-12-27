"""One local transaction per supervised transition. Never start a model or a service."""

import json
import sqlite3
import subprocess
import sys

import continuity
import incidents
from checkout import enabled, project_root, require
from cli import parser
from contract import (
    clip,
    compact,
    digest,
    document,
    fields,
    now,
    proposal,
    scope,
    token,
)
from history import legacy
from inventory import (
    READ_FAILURES,
    anchors,
    drift,
    equivalent,
    freeze,
    lineage,
    scope_issue,
    snapshot,
    subjects,
)
from observations import observe
from quality import (
    build_record,
    candidate,
    evidence_issue,
    observations_for,
    recheck,
    repairs,
    review_record,
)
from records import Records, authorize, credentials, issue
from state import (
    DB,
    HOME,
    ROLES,
    assignment,
    choices,
    first,
    handoff,
    invalidate,
    job_for,
    move,
    status,
)


class Workflow(Records):
    def propose(self, s, path):
        spec = proposal(self.root, s["scope"], path)
        s["proposal"] = spec
        current = anchors(self.root, s["scope"], spec)
        require(all(current[k] == v for k, v in s["anchors"].items()), "Protected input drift.")
        require(dict(document(path), location=str(path)) == spec, "Proposal changed during intake.")
        s["anchors"] = current
        s["plan_sha256"] = current["references"][spec["plan"]]["sha256"]
        body = {
            key: s[key]
            for key in ("id", "goal", "round", "scope", "proposal", "plan_sha256", "snapshot")
        }
        body.update(answer=s.get("answer"), anchors=s["anchors"], baseline=s["baseline"])
        s["revision"] = digest(body)
        self.db.execute("INSERT INTO revisions VALUES(?,?,?)", (s["id"], s["round"], compact(body)))

    def begin(self, a):
        marker, facts, seen = self.project()
        if a.via == "project":
            require(
                enabled(self.root, marker),
                "No active project binding. Explicit chat invocation required.",
            )
        s = {
            "id": token(),
            "via": a.via,
            "kind": a.kind,
            "goal": clip(a.goal),
            "unclear": a.unclear,
            "scope": scope(self.root, a.scope),
            "round": 1,
            "generation": 0,
            "activation": marker["activation"] if a.via == "project" else None,
            "phase": "catchup",
            "job": None,
        }
        freeze(self.root, s)
        stamp = s["snapshot"]
        if not a.refresh and seen == stamp and facts:
            s.update(facts=json.loads(facts), phase=first(s))
        require(
            bool(a.proposal) == (a.kind == "qa"), "Only direct QA starts with a required proposal."
        )
        if a.proposal:
            self.propose(s, a.proposal)
            candidate(s, s["baseline"])
        auth = issue(s)
        return dict(self.save(s, "begin", {"round": 1, "snapshot": stamp}), auth=auth)

    def stale(self, s):
        if s.get("job") and "drift" in s["job"]:
            return s["job"]["drift"]
        reason, redesign = drift(self.root, s)
        if redesign:
            s["redesign"] = True
        if reason:
            return reason
        try:
            recheck(self.db, self.root, s)
        except READ_FAILURES as exc:
            return f"Evidence invalid. {exc}"[:300]
        return None

    def reconcile_candidate(self, s):
        require(s.get("invalid", {}).get("retest"), "A new design decision is required.")
        current = subjects(self.root, s["scope"])
        require(
            anchors(self.root, s["scope"], s["proposal"]) == s["anchors"],
            "Changed input, baseline or procedure. Seek independent design review.",
        )
        require(
            equivalent(current, s["candidate"]), "Restore the exact candidate before requesting QA."
        )
        self.preserve(s)
        for key in ("result", "review", "risks"):
            s.pop(key, None)
        recheck(self.db, self.root, s)
        candidate(s, current, s.get("build"))
        s["reconciling"] = True
        self.preserve(s)

    def claim(self, s):
        require(
            not self.db.execute("SELECT 1 FROM tasks WHERE busy=1").fetchone(),
            "An assignment is still open. Wait or reconcile in its own project.",
        )
        require(s["phase"] in ROLES and not s["job"], "A worker cannot be started now.")
        reason = self.stale(s)
        if reason:
            invalidate(s, reason)
            return self.save(s, "drift", {"reason": reason})
        brief = assignment(s, self.root)
        ticket = token()
        s["job"] = {
            "ticket_hash": digest(ticket),
            "assignment": token(),
            "start": now(),
            "state": "reserved",
            "worker": None,
        }
        self.save(s, "reserved", {"role": s["phase"], "assignment": s["job"]["assignment"]})
        return {"id": s["id"], "ticket": ticket, "assignment": brief, "job": s["job"]["assignment"]}

    def remember_builder(self, s, worker, subject):
        keys = lineage(subject, s["scope"], authored=True)
        self.db.executemany(
            "INSERT INTO builders VALUES(?,?,?)",
            [(worker, key, s["id"]) for key in keys],
        )

    def launch(self, s, a, auth):
        job = job_for(s, auth)
        if a.state != "attached":
            allowed = {
                "uncertain": ("reserved",),
                "interrupted": ("attached", "uncertain"),
                "rejected": ("reserved", "uncertain"),
            }
            require(
                job["state"] in allowed[a.state], "Conflicting launch transition. Verify stoppage."
            )
            record = {"note": clip(a.note), "assignment": job["assignment"], "role": s["phase"]}
            if a.state == "rejected":
                s["reason"] = (
                    "Launch rejection confirmed. No worker to stop. Await owner direction."
                )
                move(s, "hold")
            else:
                job.update(state=a.state)
            return self.save(s, a.state, record)
        require(job["state"] in ("reserved", "uncertain"), "This assignment is no longer reserved.")
        worker = clip(a.worker)
        reused = self.db.execute(
            "SELECT 1 FROM workers WHERE id=? AND worker=?", (s["id"], worker)
        ).fetchone()
        if s["phase"] == "review":
            previous = self.db.execute("SELECT artifact FROM builders WHERE worker=?", (worker,))
            reused = reused or not lineage(s["candidate"], s["scope"]).isdisjoint(
                key for (key,) in previous
            )
        if reused:
            job.update(worker=worker, state="interrupted")
            self.reject(
                s, "reused", "The worker is not independent. Confirm stoppage before reassignment."
            )
        self.db.execute(
            "INSERT INTO workers VALUES(?,?,?,?)", (s["id"], worker, job["assignment"], s["phase"])
        )
        job.update(worker=worker, state="attached")
        if s["phase"] in ("build", "repair"):
            # A worker can edit files before it ever returns a completion record.
            self.remember_builder(s, worker, s["baseline"])
        return self.save(s, "attached", {"worker": worker, "assignment": job["assignment"]})

    def observe(self, s, a, auth):
        job = s["owner"] if s["phase"] == "owner-build" else job_for(s, auth)
        require(
            job["state"] == "attached"
            and s["phase"] in ("build", "review", "repair", "owner-build"),
            "An active check assignment is required.",
        )
        if s["phase"] == "review":
            reason = self.stale(s)
            if reason:
                job["drift"] = reason
                s["invalid"] = {"reason": reason, "candidate": s["candidate_id"]}
                self.reject(s, "drift", reason)
        prior = observations_for(self.db, job["assignment"])
        row = observe(self.root, s, job, a, prior)
        # The database keeps the original row. The public check name remains stable.
        key = a.check + ("#" + row["invocation"] if "revalidates" in row else "")
        self.db.execute(
            "INSERT INTO observations VALUES(?,?,?,?,?,?)",
            (job["assignment"], a.stage, key, compact(row), s["id"], s["round"]),
        )
        self.save(
            s, "observed", {"check": a.check, "result": row["result"], "evidence": digest(row)}
        )
        return row

    def complete_build(self, s, job, path, record):
        try:
            current = subjects(self.root, s["scope"])
            reason = scope_issue(self.root, s, current)
        except READ_FAILURES as exc:
            reason = f"Unresolved candidate. {exc}"[:300]
        if reason:
            record["reason"] = reason
            invalidate(s, reason)
            return
        summary = build_record(self.db, s, job, path, current)
        if s["phase"] == "repair":
            for key in ("review", "result", "risks", "diagnosis"):
                s.pop(key, None)
        candidate(s, current, summary)
        self.remember_builder(s, job["worker"], current)
        self.preserve(s)
        record.update(candidate=s["candidate_id"], build=summary)
        move(s, "review")

    def finish(self, s, a, auth):
        ticket = digest(auth.get("ticket"))
        prior = self.db.execute(
            "SELECT request,response FROM completions WHERE id=? AND generation=? AND ticket=?",
            (s["id"], s["generation"], ticket),
        ).fetchone()
        if prior:
            fingerprint = digest([vars(a), document(a.report) if a.report else None])
            require(prior[0] == fingerprint, "Conflicting completion. Preserve both observations.")
            return json.loads(prior[1])
        job = job_for(s, auth)
        require(
            job["state"] == "attached" and clip(a.worker) == job["worker"],
            "Finish only the attached host worker.",
        )
        step = s["phase"]
        record = {
            "note": clip(a.note),
            "worker": job["worker"],
            "role": step,
            "assignment": job["assignment"],
        }
        require(not a.fact or step == "catchup", "Only catch-up supplies project facts.")
        require(not a.proposal or step == "research", "Only research supplies a proposal.")
        require(
            not a.counterexample or step == "design", "Only design QA supplies a counterexample."
        )
        require(not a.report or step in ("build", "repair", "review"), "Unexpected report.")
        if step in ("build", "repair", "review"):
            missing = evidence_issue(self.db, s, job)
            if missing:
                self.preserve(s)
                if step != "review":
                    s["redesign"] = True
                invalidate(s, missing)
                return self.save(s, "invalidated", dict(record, reason=missing))
        fingerprint = digest([vars(a), document(a.report) if a.report else None])
        reason = None if step in ("build", "repair") else self.stale(s)
        if reason:
            record["reason"] = reason
            self.preserve(s)
            invalidate(s, reason)
        elif a.result == "blocked":
            s["reason"] = record["note"]
            move(s, "hold")
        elif a.result in ("ask", "clarify"):
            require(step == "research", "Questions belong to research.")
            s.update(unclear=True, question=record["note"])
            move(s, "question" if a.result == "ask" else "research")
        elif a.result == "revise":
            require(step == "design", "Only reviewer A can object.")
            s["challenge"] = record["note"]
            move(s, "objection")
        elif step == "catchup":
            self.remember(s, a.fact)
        elif step == "research":
            self.propose(s, a.proposal)
            move(s, "design")
        elif step == "design":
            s.update(challenge=record["note"], counterexample=clip(a.counterexample))
            record.update(revision=s["revision"], counterexample=s["counterexample"])
            s["design"] = digest(record)
            move(s, "approval")
        elif step in ("build", "repair"):
            self.complete_build(s, job, a.report, record)
        elif step == "review":
            review_record(self.db, self.root, s, job, a.report)
            record.update(evidence=s["review"]["evidence"], risks=s["risks"])
            if s["review"]["replayed"]:
                invalidate(s, "A receipt belongs to an earlier attempt. Request independent QA.")
            else:
                if s.pop("reconciling", False):
                    s.pop("invalid", None)
                move(s, "decision")
            self.preserve(s)
        elif step == "diagnose":
            s["diagnosis"] = record["note"]
            move(s, "findings")
        else:
            raise ValueError("Missing assignment data.")
        s["job"] = None
        response = self.save(s, "completed", record)
        self.db.execute(
            "INSERT INTO completions VALUES(?,?,?,?,?)",
            (s["id"], s["generation"], ticket, fingerprint, compact(response)),
        )
        return response

    def revise(self, s, path):
        change = path if type(path) is dict else document(path)
        fields(change, "goal", "replace")
        previous = s["scope"]
        boundary = scope(self.root, {**previous, **change["replace"]})
        stale = set(s) - {
            "id",
            "activation",
            "kind",
            "via",
            "unclear",
            "generation",
            "writer_hash",
            "round",
        }
        for k in stale:
            del s[k]
        _, facts, seen = self.project()
        s.update(
            round=s["round"] + 1,
            kind="plan" if s["kind"] == "plan" else "change",
            goal=clip(change["goal"]),
            scope=boundary,
        )
        freeze(self.root, s)
        if seen == s["snapshot"] and facts:
            s["facts"] = json.loads(facts)
        move(s, "research" if "facts" in s else "catchup")

    def decide(self, s, a, auth):
        action, note = a.action, clip(a.note)
        require(
            not s["job"]
            and s.get("gate")
            and s["gate"] == auth.get("gate")
            and action in choices(s),
            "Decision is stale or unavailable for this step.",
        )
        record = {
            "decision": action,
            "round": s["round"],
            "reference": note,
            "revision": s.get("revision"),
        }
        require(not a.revision or action == "revise", "Revision changes require design QA.")
        if action == "retest" and "invalid" in s:
            require(a.reconcile, "Explicit reconciliation and fresh QA required.")
            self.reconcile_candidate(s)
        else:
            require(not a.reconcile, "Reconciliation is only for an invalidated review.")
        reason = None if action in ("stop", "revise") else self.stale(s)
        if reason:
            record.update(reason=reason, applied=False)
            self.preserve(s)
            invalidate(s, reason)
        elif action in ("stop", "accept-plan"):
            move(s, "closed")
        elif action == "revise":
            replacement = s.copy()
            try:
                self.revise(replacement, a.revision)
            except READ_FAILURES as exc:
                # A failed replacement withdraws the earlier gate as well.
                s["redesign"] = True
                s.pop("approval", None)
                invalidate(
                    s, f"Resolve the replacement before independent design review. {exc}"[:300]
                )
                record.update(applied=False, reason=s["reason"])
            else:
                s = replacement
                record["replacements"] = s["scope"]
        elif action == "answer":
            s["answer"] = clip(s.get("answer", "") + "\n" + s.pop("question") + "\n" + note)
            move(s, "research")
        elif action in ("approve", "owner-build"):
            record["design"] = s["design"]
            s["approval"] = {
                "round": s["round"],
                "revision": s["revision"],
                "reference": digest(record),
                "changes": s["scope"]["changes"],
            }
            if action == "owner-build":
                s["owner"] = {"worker": "owner", "assignment": token(), "state": "attached"}
                move(s, "owner-build")
            else:
                move(s, "build")
        elif action == "accept":
            require(
                s["result"]["overall"] == "clean" or a.risks == s["risks"],
                "Explicitly acknowledge these findings and gaps using --risks.",
            )
            record.update(risks=s["risks"], overall=s["result"]["overall"])
            move(s, "closed")
        elif action == "repair":
            case = repairs(s).get(a.claim)
            require(case and a.case == case["case"], "Specify one exact, current reviewed witness.")
            record.update(claim=a.claim, case=case, candidate=s["candidate_id"])
            self.preserve(s)
            s["repair"] = dict(case, claim=a.claim, reference=digest(record))
            s["repair_basis"] = {
                "authorization": digest(s["repair"]),
                "revision": s["revision"],
                "candidate": s["candidate_id"],
                "review": s["review"],
                "build": s["build"],
            }
            s["baseline"] = s["candidate"]
            move(s, "repair")
        elif action == "retest":
            move(s, "review")
        elif action == "diagnose":
            s["permission"] = note
            move(s, "diagnose")
        else:
            raise ValueError("Unknown decision.")
        return self.save(s, "owner", record)

    def handoff_issue(self, s):
        busy = self.db.execute("SELECT 1 FROM tasks WHERE busy=1").fetchone()
        problem = continuity.obstacle(s, busy)
        if problem:
            return problem
        if incidents.blocked(s):
            return "Resolve the blocking incident in the original task."
        if self.stale(s):
            return "The checkout, candidate or evidence changed. Hold for reconciliation."
        return None

    def transfer(self, s, a):
        require(
            s["phase"] != "closed" and a.generation == s["generation"],
            "Closed task or stale generation. Check status in the original checkout.",
        )
        if a.via == "project":
            require(enabled(self.root, self.project()[0]), "Activate this exact checkout first.")
        prior = s["phase"]
        if a.checkpoint is not None:
            require(
                a.via == "chat" and a.checkpoint == continuity.checkpoint(self.db, s),
                "Stale continuation. Ask for the current checkpoint in the original chat.",
            )
            reason = self.handoff_issue(s)
            require(not reason, reason)
        self.preserve(s)
        auth = issue(s)
        s.update(phase="recovery", gate=None, transferred=True)
        s.pop("approval", None)
        s.pop("owner", None)
        if s["job"]:
            s["job"].setdefault("prior", prior)
        if a.checkpoint is not None and prior not in continuity.RECOVERY:
            # The explicit owner message can continue read-only work or re-present
            # an outstanding question. No existing gate or edit permission survives.
            if prior == "review":
                s["kind"] = "qa"
            move(s, prior)
        record = {
            "note": clip(a.note),
            "via": a.via,
            "generation": s["generation"],
            "prior": prior,
            "checkpoint": a.checkpoint,
            "assignment": s["job"]["assignment"] if s["job"] else None,
        }
        return dict(self.save(s, "transfer", record), auth=auth)

    def reconcile(self, s, a):
        job = s["job"]
        require(job and job["assignment"] == a.assignment, "No matching occupied assignment.")
        record = {"assignment": a.assignment, "note": clip(a.note), "worker": job["worker"]}
        if a.state == "partial":
            return self.save(s, "partial", record)
        if a.state == "rejected":
            require(
                not job["worker"] and job["state"] in ("reserved", "uncertain"),
                "An attached worker requires confirmed stoppage.",
            )
        if job.get("prior", s["phase"]) in ("build", "repair") and job["worker"]:
            try:
                current = subjects(self.root, s["scope"], planned=True)
            except READ_FAILURES:
                # Keep the launch provenance even when no complete output is readable.
                record["inventory"] = "unavailable"
            else:
                self.remember_builder(s, job["worker"], current)
        if s["phase"] == "recovery":
            s["job"] = None
        else:
            s["reason"] = "Assignment reconciled. Await new direction."
            move(s, "hold")
        return self.save(s, a.state, record)

    def resume(self, s, a):
        require(s["phase"] == "recovery" and not s["job"], "Reconcile the occupied slot first.")
        note = clip(a.note)
        if a.mode == "research":
            self.revise(s, {"goal": s["goal"], "replace": {}})
        elif a.mode == "qa":
            require("candidate" in s, "No frozen candidate. Start a new direct QA task.")
            if a.reconcile:
                self.reconcile_candidate(s)
            else:
                require("invalid" not in s, "Explicit reconciliation required.")
            reason = self.stale(s)
            if reason:
                invalidate(s, reason)
            else:
                s["kind"] = "qa"
                move(s, "review")
        else:
            s["kind"] = "diagnose"
            s["permission"] = note
            move(s, "diagnose")
        return self.save(s, "resume", {"note": note, "mode": a.mode})

    def run(self, a):
        if a.cmd == "project":
            return self.project_mode(a.action)
        if a.cmd == "brief":
            _, facts, old = self.project()
            stamp = snapshot(self.root)
            return {
                "stamp": stamp,
                "current": stamp == old,
                "brief": json.loads(facts) if stamp == old else None,
            }
        if a.cmd == "begin":
            return self.begin(a)
        if a.cmd == "recover":
            return self.recover()
        s = self.load(
            a.id,
            cancelling=a.cmd in ("cancel", "reconcile"),
            recovery=a.cmd == "transfer" and a.via == "chat",
        )
        if a.cmd == "transfer":
            return self.transfer(s, a)
        if a.cmd == "evidence":
            return self.evidence(s, a)
        if a.cmd == "usage":
            return continuity.usage(self.db, s)
        if a.cmd == "handoff":
            if a.prompt:
                return continuity.invitation(
                    s,
                    a,
                    status(s)["coordinator"],
                    self.handoff_issue(s),
                    continuity.checkpoint(self.db, s),
                )
            return dict(handoff(s), budget=continuity.budget(a))
        if a.cmd == "status":
            view = status(s)
            if (
                view["coordinator"] == "dispatch"
                and self.db.execute("SELECT 1 FROM tasks WHERE busy=1").fetchone()
            ):
                view.update(
                    coordinator="wait_for_slot",
                    next="Another assignment is active. Wait for its confirmed end.",
                )
            return view
        if a.cmd == "history":
            events = self.db.execute(
                "SELECT stamp,kind,data FROM events WHERE id=? ORDER BY rowid DESC LIMIT ?",
                (s["id"], a.limit),
            ).fetchall()
            return [{"time": t, "kind": k, "record": json.loads(e)} for t, k, e in reversed(events)]
        auth = credentials()
        authorize(s, auth)
        require(
            not s.get("recovery_only") or a.cmd in ("reconcile", "cancel"),
            "Project opt-in lost. Only reconcile the original slot and close this task.",
        )
        if a.cmd == "reconcile":
            return self.reconcile(s, a)
        if a.cmd == "resume":
            return self.resume(s, a)
        if a.cmd == "measure":
            require(s["phase"] not in ("closed", "recovery"), "No active coordinator.")
            return continuity.measure(self.db, s, a)
        require(
            s["phase"] != "recovery" or (a.cmd == "cancel" and not s["job"]),
            "Recovery only. Reconcile the original assignment and get explicit direction.",
        )
        if a.cmd == "incident":
            require(s["phase"] != "closed", "Already closed.")
            record = incidents.report(s, a)
            self.save(s, "incident", record)
            return record
        if incidents.blocked(s):
            require(
                a.cmd in ("cancel", "launch")
                or (a.cmd == "finish" and a.result == "blocked")
                or (a.cmd == "decide" and a.action in ("stop", "revise")),
                "Resolve the required operation or preserve the finding and stop.",
            )
        if a.cmd == "claim":
            return self.claim(s)
        if a.cmd == "launch":
            return self.launch(s, a, auth)
        if a.cmd == "observe":
            return self.observe(s, a, auth)
        if a.cmd == "finish":
            return self.finish(s, a, auth)
        if a.cmd == "decide":
            return self.decide(s, a, auth)
        if a.cmd == "submit":
            require(s["phase"] == "owner-build", "No current owner implementation.")
            record = {"role": "owner-build"}
            missing = evidence_issue(self.db, s, s["owner"])
            if missing:
                record["reason"] = missing
                invalidate(s, missing)
            else:
                self.complete_build(s, s["owner"], a.report, record)
            return self.save(s, "submit", record)
        if a.cmd == "cancel":
            require(
                s["phase"] != "closed" and not s["job"], "Already closed or worker unconfirmed."
            )
            move(s, "closed")
            return self.save(s, "cancel", {"reason": clip(a.note)})
        raise ValueError("Unknown action.")


def execute(a):
    if a.cmd == "demo":
        require(a.root == ".", "The demo creates its own project. Omit --root.")
        from demo import run

        return run(a.repair)
    root = project_root(a.root)
    require(not HOME.is_relative_to(root), "Select the checkout, not coordinator storage.")
    if a.cmd == "brief":
        require(
            a.note is None, "Legacy brief writes are unsafe. Record verified facts in catch-up."
        )
    read_only = a.cmd in (
        "status",
        "history",
        "recover",
        "brief",
        "handoff",
        "evidence",
        "usage",
    ) or (a.cmd == "project" and a.action == "status")
    old_busy, archived = legacy(HOME / "projects.sqlite3", root, a, writing=not read_only)
    if archived is not None:
        return archived
    if read_only and not DB.exists():
        if a.cmd == "project":
            return {"project": str(root), "enabled": False}
        if a.cmd == "brief":
            return {"stamp": snapshot(root), "current": False, "brief": None}
        if a.cmd == "recover":
            return {
                "open_worker": False,
                "global_busy": old_busy,
                "legacy_busy": old_busy,
                "pending": [],
            }
        raise ValueError("No records. Use recover or begin an explicit new task.")
    store = Workflow(root, read_only)
    try:
        result = store.run(a)
        if a.cmd == "recover":
            result.update(legacy_busy=old_busy, global_busy=old_busy or result["global_busy"])
        store.db.commit()
        return result
    finally:
        store.db.close()


def main():
    try:
        args = parser().parse_args()
        result = execute(args)
        if type(result) is int:
            return result
        if getattr(args, "compact", False):
            result = continuity.concise(result)
        print(compact(result))
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        sqlite3.Error,
        subprocess.SubprocessError,
        RuntimeError,
        OverflowError,
    ) as e:
        print(compact({"hold": True, "reason": str(e)[:300]}), file=sys.stderr)
        return 2
