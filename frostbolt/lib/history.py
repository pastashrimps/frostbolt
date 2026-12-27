"""Narrow read-only view of archived 0.5 records. No credentials or imported decisions."""

import json
import os
import sqlite3
from contextlib import closing

from checkout import identity, require
from contract import digest


def legacy(path, root, a, *, writing):
    if not os.path.lexists(path):
        return False, None
    require(
        path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1,
        "Resolve the linked legacy archive before proceeding.",
    )
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        busy = bool(db.execute("SELECT 1 FROM tasks WHERE busy=1").fetchone())
        require(
            not (writing and busy),
            "Unresolved 0.5 assignment. Reconcile with its original coordinator before new writes.",
        )
        if a.cmd not in ("status", "history"):
            return busy, None
        row = db.execute(
            "SELECT doc FROM tasks WHERE k=? AND id=?", (identity(root), a.id)
        ).fetchone()
        if not row:
            return busy, None
        if a.cmd == "history":
            events = db.execute(
                "SELECT stamp,kind,data FROM events WHERE id=? ORDER BY rowid DESC LIMIT ?",
                (a.id, a.limit),
            ).fetchall()
            return busy, [
                {"time": t, "kind": k, "archived": True, "record_digest": digest(json.loads(d))}
                for t, k, d in reversed(events)
            ]
        item = json.loads(row[0])
        return busy, {
            "id": a.id,
            "version": "0.5",
            "phase": item["phase"],
            "archived": True,
            "choices": [],
            "next": "Historical facts only. Never resume an old authorization.",
        }
