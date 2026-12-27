"""Atomic task records and private coordinator ownership."""

import json
import secrets
import sqlite3
import sys

from checkout import enabled, identity, require, update
from contract import compact, decode, digest, items, now, relative, token
from state import DB, first, handoff, status


def credentials():
    require(not sys.stdin.isatty(), "Pass the 0.6 authorization object on standard input.")
    raw = sys.stdin.buffer.read(4097)
    require(0 < len(raw) <= 4096, "Missing private writer. Use recover or an explicit handoff.")
    value = decode(raw)
    require(type(value) is dict, "Expected private writer credentials.")
    return value


def issue(s):
    writer = token()
    s["generation"] += 1
    s["writer_hash"] = digest(writer)
    return {"writer": writer, "generation": s["generation"]}


def authorize(s, auth):
    require(
        type(auth.get("generation")) is int
        and auth["generation"] == s["generation"]
        and secrets.compare_digest(s["writer_hash"], digest(auth.get("writer"))),
        "Missing or stale writer. Use recover and request a handoff if necessary.",
    )


class Records:
    def __init__(self, root, read_only):
        self.root = root
        self.key = identity(root)
        require(
            not DB.is_symlink() and (not DB.exists() or DB.stat().st_nlink == 1),
            "Unexpected linked database.",
        )
        self.db = sqlite3.connect(
            DB.as_uri() + ("?mode=ro" if read_only else "?mode=rwc"), uri=True, timeout=20
        )
        self.db.execute("PRAGMA trusted_schema=OFF")
        self.db.execute("BEGIN" if read_only else "BEGIN IMMEDIATE")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0 and not read_only:
            for sql in (
                "CREATE TABLE projects(k TEXT PRIMARY KEY, flag TEXT, facts TEXT, stamp TEXT)",
                "CREATE TABLE tasks(id TEXT PRIMARY KEY, k TEXT, busy INTEGER, doc TEXT)",
                "CREATE UNIQUE INDEX one_worker ON tasks(busy) WHERE busy=1",
                "CREATE TABLE events(id TEXT, stamp TEXT, kind TEXT, data TEXT)",
                (
                    "CREATE TABLE observations(assignment TEXT, stage TEXT, name TEXT, row TEXT, id TEXT, round INTEGER,"
                    " PRIMARY KEY(assignment,stage,name))"
                ),
                "CREATE TABLE receipts(run TEXT PRIMARY KEY, assignment TEXT, claim TEXT)",
                "CREATE TABLE freezes(id TEXT, round INTEGER, stamp TEXT, record TEXT)",
                "CREATE TABLE revisions(id TEXT, round INTEGER, body TEXT, PRIMARY KEY(id, round))",
                "CREATE TABLE builders(worker TEXT, artifact TEXT, id TEXT)",
                "CREATE TABLE workers(id TEXT, worker TEXT, assignment TEXT PRIMARY KEY, role TEXT)",
                "CREATE TABLE completions(id TEXT, generation INTEGER, ticket TEXT PRIMARY KEY, request TEXT, response TEXT)",
                "PRAGMA user_version=6",
            ):
                self.db.execute(sql)
        else:
            require(version == 6, "Wrong data version. Preserve old records read-only.")

    def project(self):
        row = self.db.execute(
            "SELECT flag,facts,stamp FROM projects WHERE k=?", (self.key,)
        ).fetchone()
        return (
            (json.loads(row[0]) if row[0] else None, row[1], row[2]) if row else (None, None, None)
        )

    def project_mode(self, action):
        marker = self.project()[0]
        if action != "status":
            require(
                not self.db.execute(
                    "SELECT 1 FROM tasks WHERE busy=1 AND k=?", (self.key,)
                ).fetchone(),
                "A worker is still active here. Reconcile it first.",
            )
            marker = update(self.root, marker, action == "on")
            if marker:
                marker.setdefault("activation", token())
            self.db.execute(
                "INSERT INTO projects(k,flag) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET flag=excluded.flag",
                (self.key, compact(marker) if marker else None),
            )
        return {"project": str(self.root), "enabled": enabled(self.root, marker)}

    def load(self, sid, *, cancelling=False, recovery=False):
        row = self.db.execute(
            "SELECT doc FROM tasks WHERE id=? AND k=?", (sid, self.key)
        ).fetchone()
        require(row, "No matching task in this checkout. Never resume a different project.")
        s = json.loads(row[0])
        if s.get("recovery_only"):
            require(s["phase"] in ("recovery", "closed"), "Stop-only recovery expected.")
            return s
        if s["via"] == "project" and not cancelling:
            marker = self.project()[0]
            matching = marker and marker["activation"] == s["activation"]
            if recovery and s["job"]:
                try:
                    active = matching and enabled(self.root, marker)
                except (OSError, ValueError):
                    active = False
                if not active:
                    s["recovery_only"] = True
            elif not matching:
                s["phase"] = "closed"
            elif s["phase"] != "closed":
                require(enabled(self.root, marker), "Project opt-in is off. Stop the worker first.")
        return s

    def save(self, s, event, details):
        if event in ("completed", "stopped", "rejected", "invalidated"):
            s["last_assignment"] = {"id": details["assignment"], "outcome": event}
        self.db.execute(
            "INSERT INTO tasks VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET busy=excluded.busy,doc=excluded.doc",
            (s["id"], self.key, int(bool(s["job"])), compact(s)),
        )
        self.db.execute(
            "INSERT INTO events VALUES(?,?,?,?)", (s["id"], now(), event, compact(details))
        )
        response = status(s)
        if s.get("gate"):
            response["gate"] = s["gate"]
        return response

    def preserve(self, s):
        saved = {
            key: s[key]
            for key in ("candidate", "candidate_id", "build", "review", "result", "invalid")
            if key in s
        }
        self.db.execute(
            "INSERT INTO freezes VALUES(?,?,?,?)", (s["id"], s["round"], now(), compact(saved))
        )

    def reject(self, s, event, reason):
        # Persist the failed transition and the occupied slot even though the CLI exits 2.
        self.save(s, event, {"reason": reason})
        self.db.commit()
        raise ValueError(reason)

    def evidence(self, s, a):
        entries = []
        for (value,) in self.db.execute(
            "SELECT row FROM observations WHERE id=? AND round=? ORDER BY rowid",
            (s["id"], s["round"]),
        ):
            row = json.loads(value)
            if a.check and a.check != row["check"]:
                continue
            link = {
                k: row[k]
                for k in (
                    "invocation",
                    "claim",
                    "check",
                    "stage",
                    "result",
                    "reviewer",
                    "subject",
                    "cwd",
                )
            }
            link.update(sha256=digest(row))
            if "revalidates" in row:
                link["revalidates"] = row["revalidates"]
            entries.append(link)
        return {
            "revision": s.get("revision"),
            "candidate": s.get("candidate_id"),
            "observations": entries,
            "reports": handoff(s)["evidence"],
        }

    def remember(self, s, names):
        facts = []
        for item in items(names, relative):
            path = self.root / item
            require(path.resolve() == path and path.is_file(), "Fact must name a checkout file.")
            facts.append({"path": item, "snapshot": s["snapshot"]})
        require(facts, "Return factual sources. Never cache a task summary.")
        self.db.execute(
            "INSERT INTO projects(k,facts,stamp) VALUES(?,?,?) ON CONFLICT(k) "
            "DO UPDATE SET facts=excluded.facts, stamp=excluded.stamp",
            (self.key, compact(facts), s["snapshot"]),
        )
        s.update(facts=facts, phase=first(s))

    def recover(self):
        rows = self.db.execute("SELECT doc FROM tasks WHERE k=? ORDER BY rowid DESC", (self.key,))
        tasks = []
        for (value,) in rows:
            s = json.loads(value)
            marker = self.project()[0] if s["via"] == "project" else None
            if (
                s["via"] == "project"
                and not s["job"]
                and (not marker or marker["activation"] != s["activation"])
            ):
                continue
            summary = status(s)
            tasks.append(
                {
                    k: summary[k]
                    for k in (
                        "id",
                        "generation",
                        "phase",
                        "round",
                        "goal",
                        "assignment",
                        "worker",
                        "state",
                        "next",
                        "last_assignment",
                    )
                    if k in summary
                }
            )
        busy = next((item for item in tasks if "assignment" in item), {})
        busy_anywhere = bool(self.db.execute("SELECT 1 FROM tasks WHERE busy=1").fetchone())
        return dict(
            busy,
            open_worker=bool(busy),
            global_busy=busy_anywhere,
            pending=[i for i in tasks if i["phase"] != "closed" and i != busy],
        )
