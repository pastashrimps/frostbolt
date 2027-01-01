"""One profile-local ledger. Dashboard reads presentations, never writer credentials."""
from __future__ import annotations
from contextlib import contextmanager
from pathlib import Path
import fcntl
import json
import os
import sqlite3
import time

VERSION = "1.6.8"
WORKER_LIMIT_MINUTES = 60
DATA = "plugin-data/frostbolt"
LIMIT = 1600

class Refused(Exception):
    """A safe, actionable message for the owner."""

def require(ok, message):
    if not ok:
        raise Refused(message)

def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))

def valid_id(value):
    return type(value) is str and 1 <= len(value) <= 512 and value.isprintable() and value == value.strip()

def directory(path):
    path = Path(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not path.is_symlink() and path.is_dir() and path.stat().st_uid == os.getuid(),
            "The private Frostbolt folder needs to be owned by this account and free of links.")
    if path.stat().st_mode & 0o077:
        path.chmod(0o700)
    return path

def home_data(home):
    home = Path(home).resolve(strict=True)
    path = home/DATA
    require(path.resolve() == path, "The Frostbolt data path cannot contain links.")
    return directory(path)

def checkfile(path):
    require(not path.is_symlink() and (not path.exists() or (
        path.is_file() and path.stat().st_nlink == 1 and path.stat().st_uid == os.getuid()
    )), "A Frostbolt record is linked or has an unexpected owner.")
    return path

@contextmanager
def exclusive(root):
    with checkfile(root/"run.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("Another Frostbolt handoff is running. Wait for it to stop or reach a decision.") from None
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

def locked(root):
    try:
        with exclusive(root):
            return False
    except Refused:
        return True

def now():
    return int(time.time()*1000)

class Store:
    def __init__(self, home):
        self.root = home_data(home)
        self.file = checkfile(self.root/"desk.sqlite3")
        if not self.file.exists():
            with self.connect(write=True) as db:
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS runs (
                      id TEXT PRIMARY KEY, session TEXT, touched INTEGER,
                      public TEXT NOT NULL, private TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS events (
                      seq INTEGER PRIMARY KEY, run TEXT, stamp INTEGER, kind TEXT,
                      actor TEXT, title TEXT, detail TEXT, job TEXT
                    );
                    CREATE TABLE IF NOT EXISTS orders (
                      seq INTEGER PRIMARY KEY, run TEXT, job TEXT, op TEXT, message TEXT,
                      state TEXT, stamp INTEGER
                    );
                    CREATE INDEX IF NOT EXISTS by_session ON runs(session,touched);
                    CREATE INDEX IF NOT EXISTS by_run ON events(run,seq);
                    CREATE INDEX IF NOT EXISTS jobs ON orders(run,job,seq);
                """)
            self.file.chmod(0o600)
        else:
            with self.connect() as db:
                ready = db.execute("SELECT 1 FROM sqlite_master WHERE name='orders'").fetchone()
                require(ready, "Frostbolt data is still initializing. Refresh the pane.")

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.file, timeout=8)
        db.row_factory = sqlite3.Row
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    @staticmethod
    def row(db, session, run=None):
        require(valid_id(session), "Choose a saved local conversation first.")
        if run:
            return db.execute("SELECT * FROM runs WHERE session=? AND id=?", (session,run)).fetchone()
        return db.execute("SELECT * FROM runs WHERE session=? ORDER BY touched DESC,rowid DESC LIMIT 1",
                          (session,)).fetchone()

    def load(self, session):
        with self.connect() as db:
            row = self.row(db, session)
            return (json.loads(row["public"]), json.loads(row["private"])) if row else (None, None)

    def pending_qa_designer(self):
        """A direct QA consultation can occupy the profile before coordinator begin."""
        with self.connect() as db:
            return db.execute("""SELECT 1 FROM runs
                WHERE json_extract(private,'$.startingQA')=1
                  AND json_extract(private,'$.active.consult.launched')=1
                  AND coalesce(json_extract(private,'$.active.consult.terminal'),0)=0
                LIMIT 1""").fetchone() is not None

    def save(self, session, view, state):
        require(valid_id(session), "A conversation is required.")
        with self.connect(True) as db:
            cur = db.execute("""INSERT INTO runs(id,session,touched,public,private) VALUES(?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET touched=excluded.touched,
                    public=excluded.public,private=excluded.private WHERE session=excluded.session""",
                    (view["id"], session, now(), encode(view), encode(state)))
            require(cur.rowcount == 1, "The chat changed. Use Frostbolt: status in the current chat.")

    @staticmethod
    def pending_test(db,session):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='test_previews'").fetchone():return None
        row=db.execute("SELECT preview FROM test_previews WHERE session=?",(session,)).fetchone()
        return json.loads(row[0]) if row else None

    def test_preview(self,session,preview):
        require(valid_id(session),"Open a saved local conversation first.")
        with self.connect(True) as db:
            db.execute("CREATE TABLE IF NOT EXISTS test_previews(session TEXT PRIMARY KEY, preview TEXT NOT NULL)")
            if preview:
                db.execute("INSERT OR REPLACE INTO test_previews VALUES(?,?)",(session,encode(preview)))
            else:
                db.execute("DELETE FROM test_previews WHERE session=?",(session,))

    def move(self, old, new):
        if not valid_id(old) or not valid_id(new) or old==new:
            return
        with self.connect(True) as db:
            require(not self.row(db,new),"Another project already belongs to that chat.")
            db.execute("UPDATE runs SET session=? WHERE session=?", (new,old))
            if self.pending_test(db,old):
                require(not self.pending_test(db,new),"A test preview already belongs to the new chat.")
                db.execute("UPDATE test_previews SET session=? WHERE session=?",(new,old))

    def offered(self, target, run, request):
        """Lookup by an explicit current invitation. Never return a different chat's status on refusal."""
        with self.connect() as db:
            require(not self.row(db,target),"Use a fresh chat with no Frostbolt projects.")
            row=db.execute("SELECT session FROM runs WHERE id=? AND json_extract(public,'$.handoff')=?",
                           (run,request)).fetchone()
            require(row and row["session"]!=target and self.row(db,row["session"])["id"]==run,
                    "That continuation is stale or unavailable. Ask for a new handoff in the original chat.")
            return row["session"]

    def transfer(self, origin, target, run, code):
        with self.connect(True) as db:
            row=self.row(db,origin)
            require(row and row["id"]==run and not self.row(db,target),"A chat changed. Keep using the current coordinator.")
            v=json.loads(row["public"])
            require(v["code"]==code and not v.get("running"),"The handoff changed. Stay in the original chat.")
            db.execute("UPDATE runs SET session=?,touched=? WHERE id=? AND session=?",(target,now(),run,origin))

    @staticmethod
    def emit(db, run, kind, actor, title, detail="", job=""):
        db.execute("INSERT INTO events(run,stamp,kind,actor,title,detail,job) VALUES(?,?,?,?,?,?,?)",
                   (run, now(), kind, actor, str(title)[:240], str(detail)[:3000], job))

    def log(self, run, kind, actor, title, detail="", job=""):
        with self.connect(True) as db:
            self.emit(db,run,kind,actor,title,detail,job)

    def snapshot(self,session,run=None):
        out = dict(version=VERSION,workerLimitMinutes=WORKER_LIMIT_MINUTES,session=session,run=None,history=[],events=[],controls=[])
        if not session or session=="new":
            return out
        with self.connect() as db:
            rec = self.row(db,session,run)
            if not run:
                preview=self.pending_test(db,session)
                if preview:out["testPreview"]=preview
            for prev in db.execute("SELECT id,touched,json_extract(public,'$.goal') AS goal, json_extract(public,'$.phase') AS phase FROM runs WHERE session=? ORDER BY touched DESC,rowid DESC LIMIT 40",(session,)):
                out["history"].append(dict(prev))
            if rec is None:
                require(not run,"Unknown run in this chat.")
                return out
            view = out["run"] = json.loads(rec["public"])
            key = rec["id"]
            out["archived"] = out["history"][0]["id"] != key
            out["updated"] = rec["touched"]
            out["events"] = [dict(r) for r in db.execute(
                "SELECT * FROM events WHERE run=? ORDER BY seq DESC LIMIT 400",(key,))]
            out["controls"] = [dict(r) for r in db.execute(
                "SELECT * FROM orders WHERE run=? ORDER BY seq DESC LIMIT 60",(key,))]
        if view.get("running") and not locked(self.root):
            view.update(running=False,interrupted=True,job="",choices=["recover"],
                        attention="The host turn ended unexpectedly. Check recovery before starting anything else.")
        return out


    def control(self, session, run, job, op, message=""):
        require(op in {"steer","pause","auto","manual","stop","extend","now"}, "Use a supported live control.")
        require(valid_id(run) and valid_id(job) and type(message) is str,
                "Missing worker identity. Refresh and try again.")
        message = message.strip()
        require(op != "steer" or (0<len(message)<=1200 and "\0" not in message),
                "Write a steering note of up to 1,200 characters.")
        require(locked(self.root), "No worker is active.")
        with self.connect(True) as db:
            row = self.row(db,session)
            require(row and row["id"]==run, "This project is no longer current.")
            v = json.loads(row["public"])
            require(v.get("running") and v.get("job")==job, "This worker has finished. Refresh the project.")
            if op in ("steer","extend","now"):
                worker=next((w for w in reversed(v.get("workers",[])) if w.get("job")==job),{})
                require(worker and not worker.get("terminal"),"The assigned worker is finishing. Wait for the next handoff.")
                require(worker.get("steering")!="closed","This worker is finishing. Pause the next handoff to add guidance.")
                if op in ("extend","now"):
                    require(worker.get("steering")=="open","The steering window is unavailable.")
                if op=="extend":
                    require(not db.execute("SELECT 1 FROM orders WHERE run=? AND job=? AND op='extend'",(run,job)).fetchone(),
                            "This handoff has already been extended.")
            pending = db.execute("SELECT op,message FROM orders WHERE run=? AND job=? AND state IN ('queued','sent')",
                                 (run,job)).fetchall()
            require(len(pending)<12 and not any(p["op"]=="stop" or
                    (p["op"]==op and p["message"]==message) for p in pending),
                    "That control is already pending or the worker has been asked to stop.")
            seq = db.execute("INSERT INTO orders(run,job,op,message,state,stamp) VALUES(?,?,?,?,?,?)",
                       (run,job,op,message,"queued",now())).lastrowid
            self.emit(db,run,"control","You",dict(steer="Steering note queued",pause="Pause requested",extend="More time to steer requested",now="Skip window requested",
                manual="Manual handoffs requested",auto="Automatic handoffs requested",stop="Stop requested")[op],
                message,job)
        return {"id":seq,"state":"queued"}

    def pending(self, run, job):
        with self.connect() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM orders WHERE run=? AND job=? AND state='queued' ORDER BY seq",(run,job))]

    def ack(self, run, job, seq, state):
        with self.connect(True) as db:
            old = db.execute("SELECT * FROM orders WHERE run=? AND job=? AND seq=?", (run,job,seq)).fetchone()
            if not old or old["state"] not in ("queued","sent"):
                return
            db.execute("UPDATE orders SET state=? WHERE seq=?", (state,seq))
            desc = dict(sent="Sent to Hermes · waiting for pickup",received="Worker picked up your note",
                        applied="Control applied",unconfirmed="Worker ended before confirmed pickup",
                        late="Arrived after the worker stopped",refused="Hermes declined the control")
            self.emit(db,run,"control","Hermes",desc[state],old["message"] or old["op"],job)

    def expire(self, run, job):
        with self.connect() as db:
            rest = [(r[0],r[1]) for r in db.execute(
                "SELECT seq,state FROM orders WHERE run=? AND job=? AND state IN ('queued','sent')",(run,job))]
        for seq,state in rest:
            self.ack(run,job,seq,"unconfirmed" if state=="sent" else "late")
