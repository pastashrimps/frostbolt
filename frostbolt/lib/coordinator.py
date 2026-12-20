"""Small supervised state machine for Codex. All calls are local and synchronous."""

import argparse
import json
import re
import secrets
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from checkout import enabled, identity, project_root, require, snapshot, update
from evidence import audit, gap

HOME = Path(__file__).resolve().parents[1]
KIT = HOME.parent / "skills"
ROLES = {
    "catchup": "Recover facts and source links. Read only. Return a short project brief.",
    "research": "Recommend a plan, risks, scope, exclusions, independent examples and tests. No edits.",
    "design": "Reviewer A. Challenge the plan independently. Try a wrong implementation. Return done or revise. No edits.",
    "build": "Only the approved change. Establish baseline, preserve expectations, collect tests and links. Stop on drift.",
    "review": "Reviewer B. Assess this exact candidate independently. Check each approved claim. Return receipt IDs, gaps and limits. No product edits.",
    "diagnose": "Investigate only the authorized symptom. Preserve the failure. No fixes. Return cause, confidence and uncertainties.",
    "repair": "One approved repair against the reviewed case. Preserve the original failure and tests. No other edits.",
}
WAIT = {
    "question": ["answer", "revise", "stop"],
    "approval": ["approve", "revise", "stop"],
    "objection": ["revise", "stop"],
    "decision": ["accept", "diagnose", "repair", "retest", "revise", "stop"],
    "findings": ["diagnose", "revise", "stop"],
    "hold": ["revise", "stop"],
}
CHANGE = {"build", "repair"}


def now():
    return datetime.now(timezone.utc).isoformat()


def token():
    return secrets.token_hex(12)


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def clip(value):
    require(
        isinstance(value, str) and 0 < len(value.strip()) <= 1800,
        "Use a nonempty summary of at most 1800 characters.",
    )
    return value.strip()


def feature_id(value):
    require(value is None or re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", value), "Invalid feature ID.")
    return value


def skill(s):
    return {
        "catchup": "altertime",
        "research": "grill-with-docs" if s["unclear"] else None,
        "build": "tdd" if s["testable"] else None,
        "repair": "tdd" if s["testable"] else None,
        "review": "iceblock",
        "diagnose": "diagnosing-bugs",
    }.get(s["phase"])


def choices(s):
    actions = list(WAIT.get(s["phase"], []))
    if s["phase"] == "findings" and s.get("finding_for") == "decision":
        actions += ["retest", "accept", "repair"]
    if "repair" in actions and (
        not s.get("plan") or not s.get("approved") or s.get("result", {}).get("outcome") != "VIOLATION"
    ):
        actions.remove("repair")
    if s["kind"] == "plan" and "approve" in actions:
        actions.remove("approve")
        actions.insert(0, "accept-plan")
    return actions


def phase(s, name):
    s["phase"] = name
    s["gate"] = token() if name in WAIT else None
    s["job"] = None


def halt(s, why):
    s["reason"] = why
    phase(s, "hold")


def schedule(s, key):
    s["snapshot"] = key
    s["round"] += 1
    for item in (
        "plan",
        "challenge",
        "approval",
        "approved",
        "question",
        "diagnosis",
        "finding_for",
        "review",
        "result",
        "builder",
        "reason",
        "repair",
        "checks",
    ):
        s.pop(item, None)
    phase(s, "catchup" if not s.get("brief") else first(s))


def first(s):
    return {"qa": "review", "diagnose": "diagnose"}.get(s["kind"], "research")


def status(s):
    p = s["phase"]
    view = {k: s[k] for k in ("id", "via", "kind", "round", "phase", "goal", "feature", "snapshot")}
    if s["job"]:
        view.update(waiting_for=p, ticket=s["job"]["ticket"], next="Wait for this worker.")
    elif p in ROLES:
        view.update(next="claim", skill=skill(s))
    elif p in WAIT:
        view.update(gate=s["gate"], choices=choices(s), next="Ask the owner and stop.")
        for k in ("reason", "question", "plan", "challenge", "review", "result", "diagnosis"):
            if k in s:
                view[k] = s[k]
    else:
        view.update(next="Closed. No further work or release authorized.")
    return view


def assignment(s, root):
    p = s["phase"]
    roles = {
        "research": ("brief", "answer", "revision_request"),
        "design": ("brief", "answer", "plan"),
        "build": ("plan", "challenge", "approval", "answer"),
        "review": ("plan", "challenge", "approval", "baseline", "checks"),
        "repair": ("plan", "challenge", "repair", "result", "diagnosis"),
        "diagnose": ("plan", "result", "review", "permission"),
    }
    fields = ("goal", "feature", "snapshot") + roles.get(p, ())
    payload = {k: s[k] for k in fields if k in s}
    guide = skill(s)
    if guide:
        path = KIT / guide / "SKILL.md"
        require(
            path.is_file() and not path.is_symlink(), f"Missing selected guide {guide}. Hold this job."
        )
        payload.update(guide=str(path))
    if p == "review" and s.get("repair"):
        payload["regression"] = s["repair"]
    if p == "review" and s.get("builder"):
        payload["candidate"] = s["builder"]
    duty = ROLES[p]
    if p == "research" and s["unclear"]:
        duty = (
            "If a material product choice remains, return just one question with a recommendation "
            "and stop. Otherwise, " + duty[0].lower() + duty[1:]
        )
    return dict(role=p, duty=duty, root=str(root), skill=guide, inputs=payload)


class Store:
    def __init__(self, root, read_only=False):
        self.root = root
        self.key = identity(root)
        db = HOME / "projects.sqlite3"
        require(not db.is_symlink(), "Unexpected linked database.")
        self.db = (
            sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=12)
            if read_only
            else sqlite3.connect(db, timeout=12)
        )
        self.db.execute("PRAGMA trusted_schema=OFF")
        if read_only:
            return
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS projects(k TEXT PRIMARY KEY, flag TEXT, brief TEXT, stamp TEXT);
          CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, k TEXT, busy INTEGER, doc TEXT);
          CREATE UNIQUE INDEX IF NOT EXISTS one_worker ON tasks(busy) WHERE busy=1;
          CREATE TABLE IF NOT EXISTS events(id TEXT, stamp TEXT, kind TEXT, data TEXT);
        """)
        self.db.execute("BEGIN IMMEDIATE")

    def project(self):
        row = self.db.execute("SELECT flag,brief,stamp FROM projects WHERE k=?", (self.key,)).fetchone()
        return (json.loads(row[0]) if row[0] else None, row[1], row[2]) if row else (None, None, None)

    def remember(self, note, stamp):
        self.db.execute(
            "INSERT INTO projects(k,brief,stamp) VALUES(?,?,?) ON CONFLICT(k) "
            "DO UPDATE SET brief=excluded.brief, stamp=excluded.stamp",
            (self.key, clip(note), stamp),
        )

    def project_mode(self, action):
        marker = self.project()[0]
        if action != "status":
            require(
                not self.db.execute("SELECT 1 FROM tasks WHERE busy=1 AND k=?", (self.key,)).fetchone(),
                "A worker is still active in this checkout. Stop it before changing project mode.",
            )
            marker = update(self.root, marker, action == "on")
            if not marker:
                rows = self.db.execute("SELECT doc FROM tasks WHERE k=?", (self.key,)).fetchall()
                for (document,) in rows:
                    item = json.loads(document)
                    if item["via"] == "project" and item["phase"] != "closed":
                        phase(item, "closed")
                        self.save(item, "project-off", {})
            self.db.execute(
                "INSERT INTO projects(k,flag) VALUES(?,?) ON CONFLICT(k) "
                "DO UPDATE SET flag=excluded.flag",
                (self.key, compact(marker) if marker else None),
            )
        return dict(project=str(self.root), enabled=enabled(self.root, marker))

    def idle(self):
        require(
            not self.db.execute("SELECT 1 FROM tasks WHERE busy=1").fetchone(),
            "A Frostbolt assignment is still open. Wait for it or recover the stopped worker in its own session.",
        )

    def load(self, sid, *, cancelling=False):
        row = self.db.execute("SELECT doc FROM tasks WHERE id=? AND k=?", (sid, self.key)).fetchone()
        require(
            row,
            "No matching session in this checkout. Do not guess an ID or resume a different project.",
        )
        s = json.loads(row[0])
        if not cancelling and s["via"] == "project" and not enabled(self.root, self.project()[0]):
            require(s["phase"] == "closed", "Project opt-in is off. Start a new explicit chat.")
        return s

    def save(self, s, event, details):
        self.db.execute(
            "INSERT INTO tasks VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "busy=excluded.busy, doc=excluded.doc",
            (s["id"], self.key, int(bool(s["job"])), compact(s)),
        )
        self.db.execute("INSERT INTO events VALUES(?,?,?,?)", (s["id"], now(), event, compact(details)))
        return status(s)

    def begin(self, a):
        marker, brief, seen = self.project()
        if a.via == "project":
            require(
                enabled(self.root, marker),
                "No active project binding. Explicit chat invocation required.",
            )
        stamp = snapshot(self.root)
        s = dict(
            id=token(),
            via=a.via,
            kind=a.kind,
            goal=clip(a.goal),
            unclear=a.unclear,
            testable=not a.no_tdd,
            feature=feature_id(a.feature),
            workers=[],
            round=0,
            brief=brief if stamp == seen and not a.refresh else None,
        )
        schedule(s, stamp)
        return self.save(
            s, "begin", dict(goal=s["goal"], feature=s["feature"], stamp=stamp, kind=a.kind)
        )

    def claim(self, s):
        self.idle()
        p = s["phase"]
        require(p in ROLES and not s["job"], "A worker cannot be started now.")
        if snapshot(self.root) != s["snapshot"]:
            halt(s, "Checkout changed before handoff. Reassess the plan and approval.")
            return self.save(s, "drift", dict(before=p))
        job = assignment(s, self.root)
        s["job"] = dict(ticket=token(), start=now())
        self.save(
            s, "claim", dict(role=p, skill=job["skill"], start=s["job"]["start"], stamp=s["snapshot"])
        )
        return dict(id=s["id"], ticket=s["job"]["ticket"], assignment=job)

    def finish(self, s, a):
        p, job = s["phase"], s["job"]
        require(job and a.ticket == job["ticket"], "Missing, stale or foreign assignment.")
        worker, note = clip(a.worker), clip(a.note)
        require(worker not in s["workers"], "Use a fresh worker for each assignment.")
        require(not (a.run or a.seal) or p == "review", "Only reviewer B supplies Iceblock receipts.")
        require(not a.feature or p == "research", "Select the feature before the design review.")
        require(not a.changes or p in CHANGE, "Only the builder reports modified paths.")
        s["workers"].append(worker)
        key = snapshot(self.root)
        recorded = dict(role=p, worker=worker, note=note, result=a.result, stamp=key)
        if key != s["snapshot"] and p not in CHANGE:
            if p == "review":
                s["result"] = gap("Checkout changed during independent verification.")
                s["review"] = note
            halt(
                s,
                "Unexpected checkout change during a read-only step. Preserve evidence and investigate.",
            )
        elif a.result == "blocked":
            halt(s, note)
        elif a.result == "ask":
            require(p == "research", "Only planning may ask a design question.")
            s.update(question=note, unclear=True)
            phase(s, "question")
        elif a.result == "clarify":
            require(
                p == "research" and not s["unclear"], "Clarification is already active or unavailable."
            )
            s.update(unclear=True, revision_request=note)
            phase(s, "research")
        elif a.result == "revise":
            require(p == "design", "Only reviewer A can return a design objection.")
            s["challenge"] = note
            phase(s, "objection")
        elif p == "catchup":
            self.remember(note, key)
            s["brief"] = note
            phase(s, first(s))
        elif p == "research":
            if a.feature:
                require(
                    not s["feature"] or s["feature"] == a.feature, "Do not replace a requested feature."
                )
                s["feature"] = feature_id(a.feature)
            s["plan"] = note
            phase(s, "design")
        elif p == "design":
            s["challenge"] = note
            phase(s, "approval")
        elif p in CHANGE:
            require(
                a.changes,
                "Supply --changes with file paths and evidence locations, excluding conclusions.",
            )
            s["builder"] = clip(a.changes)
            recorded.update(changes=s["builder"])
            s["snapshot"] = key
            phase(s, "review")
        elif p == "review":
            s["reviewed_since"] = job["start"]
            s["result"] = audit(self.root, s["feature"], job["start"], a.run, a.seal)
            s["review"] = note
            recorded["receipt"] = s["result"]
            phase(s, "decision")
        elif p == "diagnose":
            s["diagnosis"] = note
            phase(s, "findings")
        return self.save(s, "finish", recorded)

    def decide(self, s, a):
        action, note = a.action, clip(a.note)
        require(
            not s["job"] and s["gate"] and a.gate == s["gate"] and action in choices(s),
            "Decision is stale or unavailable for this step.",
        )
        event = dict(decision=action, owner=note, step=s["phase"], prior=s["snapshot"])
        if action == "stop":
            phase(s, "closed")
        else:
            key = snapshot(self.root)
            if action == "revise":
                _, brief, seen = self.project()
                s["brief"] = brief if seen == key else None
                s["revision_request"] = note
                s.pop("answer", None)
                s["kind"] = "plan" if s["kind"] == "plan" else "change"
                schedule(s, key)
            elif key != s["snapshot"]:
                halt(
                    s,
                    "The reviewed version changed. Approval did not transfer. Request a revised plan.",
                )
                event.update(applied=False)
            elif action in ("accept", "repair") and not self.current(s):
                event.update(applied=False)
                s["result"] = gap(
                    "Evidence changed since QA. Review the original receipt and the new scope."
                )
                phase(s, "decision")
            elif action in ("accept", "accept-plan"):
                phase(s, "closed")
            elif action == "answer":
                s["answer"] = (s.get("answer", "") + "\n" + s.pop("question") + "\n" + note).strip()[
                    -3000:
                ]
                phase(s, "research")
            elif action == "approve":
                s.update(approved=True, approval=note, baseline=key)
                phase(s, "build")
            elif action == "diagnose":
                if s["phase"] != "findings":
                    s["finding_for"] = s["phase"]
                s["permission"] = note
                phase(s, "diagnose")
            elif action == "repair":
                s.update(repair=note, baseline=key)
                phase(s, "repair")
            elif action == "retest":
                s["checks"] = note
                phase(s, "review")
        return self.save(s, "owner", event)

    def current(self, s):
        previous = s.get("result", {})
        if previous.get("outcome") not in ("TESTED", "VIOLATION"):
            return True
        fresh = audit(
            self.root, s["feature"], s["reviewed_since"], previous["run"], previous["seal_sha256"]
        )
        return fresh == previous

    def run(self, a):
        if a.cmd == "project":
            return self.project_mode(a.action)
        if a.cmd == "brief":
            stamp = snapshot(self.root)
            if a.note:
                self.idle()
                self.remember(a.note, stamp)
            _, note, old = self.project()
            return dict(stamp=stamp, current=stamp == old, brief=note if stamp == old else None)
        if a.cmd == "begin":
            return self.begin(a)
        if a.cmd == "recover":
            row = self.db.execute("SELECT doc FROM tasks WHERE k=? AND busy=1", (self.key,)).fetchone()
            if not row:
                return {"open_worker": False}
            state = json.loads(row[0])
            return {
                "id": state["id"],
                "phase": state["phase"],
                "ticket": state["job"]["ticket"],
                "next": "Confirm the worker has stopped before cancellation. This grants no new permissions.",
            }
        s = self.load(a.id, cancelling=a.cmd == "cancel")
        if a.cmd == "status":
            return status(s)
        if a.cmd == "history":
            events = self.db.execute(
                "SELECT stamp,kind,data FROM events WHERE id=? ORDER BY rowid DESC LIMIT ?",
                (s["id"], a.limit),
            ).fetchall()
            return [dict(time=t, kind=k, record=json.loads(e)) for t, k, e in reversed(events)]
        if a.cmd == "claim":
            return self.claim(s)
        if a.cmd == "finish":
            return self.finish(s, a)
        if a.cmd == "decide":
            return self.decide(s, a)
        if a.cmd == "cancel":
            require(s["phase"] != "closed", "Already closed.")
            require(
                not s["job"] or a.stopped_ticket == s["job"]["ticket"],
                "Wait until the worker has stopped. Supply --stopped-ticket to close the abandoned assignment.",
            )
            phase(s, "closed")
            return self.save(s, "cancel", dict(reason=clip(a.note)))
        raise ValueError("Unknown action.")


def parser():
    p = argparse.ArgumentParser(
        prog="frostbolt",
        allow_abbrev=False,
        description="Private, supervised Codex handoffs. No services or model calls.",
    )
    p.add_argument(
        "--root",
        default=".",
        help="Exact project directory. Defaults to the Git root or current directory.",
    )
    actions = p.add_subparsers(dest="cmd", required=True)

    def command(name, task=False):
        sub = actions.add_parser(name, allow_abbrev=False)
        if task:
            sub.add_argument("id")
        return sub

    demo = actions.add_parser(
        "demo", allow_abbrev=False, help="Rehearse a CSV review in a disposable project."
    )
    demo.add_argument(
        "--repair",
        action="store_true",
        help="Repeat the example and authorize one sample repair and retest.",
    )
    command("project").add_argument("action", choices=("on", "off", "status"))
    command("brief").add_argument("--note")
    command("recover")
    b = command("begin")
    b.add_argument("--goal", required=True)
    b.add_argument("--via", choices=["chat", "project"], required=True)
    b.add_argument("--feature")
    b.add_argument("--kind", choices=["plan", "change", "qa", "diagnose"], default="change")
    b.add_argument("--unclear", action="store_true")
    b.add_argument("--no-tdd", action="store_true")
    b.add_argument("--refresh", action="store_true")
    for name in ("status", "claim"):
        command(name, True)
    command("history", True).add_argument("--limit", type=int, choices=range(1, 21), default=3)
    c = command("cancel", True)
    c.add_argument("--note", required=True)
    c.add_argument("--stopped-ticket")
    f = command("finish", True)
    f.add_argument("ticket")
    f.add_argument("--worker", required=True)
    f.add_argument("--note", required=True)
    f.add_argument("--result", choices=["done", "blocked", "ask", "clarify", "revise"], default="done")
    for flag in ("run", "seal", "feature", "changes"):
        f.add_argument("--" + flag)
    d = command("decide", True)
    d.add_argument("gate")
    d.add_argument("action", choices=sorted(set().union(*WAIT.values(), {"accept-plan"})))
    d.add_argument("--note", required=True)
    return p


def main():
    a = parser().parse_args()
    store = None
    try:
        if a.cmd == "demo":
            require(a.root == ".", "The demo creates its own project. Omit --root.")
            from demo import run

            return run(a.repair)
        root = project_root(a.root)
        require(
            not HOME.is_relative_to(root),
            "Choose the target checkout, not the coordinator's storage directory.",
        )
        if a.cmd == "project" and a.action == "status" and not (HOME / "projects.sqlite3").exists():
            print(compact(dict(project=str(root), enabled=False)))
            return 0
        read_only = a.cmd in ("status", "history", "recover") or (
            a.cmd == "project" and a.action == "status"
        )
        store = Store(root, read_only=read_only)
        result = store.run(a)
        store.db.commit()
        print(compact(result))
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        sqlite3.Error,
        subprocess.SubprocessError,
        TimeoutError,
        RecursionError,
    ) as e:
        print(compact(dict(hold=True, reason=str(e)[:300])), file=sys.stderr)
        return 2
    finally:
        if store:
            store.db.close()
