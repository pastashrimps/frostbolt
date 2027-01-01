"""Exercise stop, pause, partial delivery and interrupted test/correction helpers."""

import json, os, secrets, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generated import Tester, GOAL, WRONG, CASES
from exercise import Flow, Store, Refused
from frostbolt import assist
from manage import still_running


class Interruptible(Tester):
    interrupt = None
    instruction = None
    read_details = False

    def run(self, flow, assignment, worker):
        role = worker["role"]
        if role == self.interrupt:
            assert role in ("tests", "correct")
            assert flow.view["phase"] == role and flow.view["job"] == worker["job"]
            if self.instruction == "uncertain":
                a = flow.s["active"]
                a["launched"] = True
                flow.attach(worker, "sa-" + secrets.token_hex(6), "fixture", "local")
                assert still_running(flow.db.root)
                raise Refused("Fixture dropped the helper's terminal response.")
            flow.db.control(flow.session, flow.view["id"], worker["job"], self.instruction)
        if role == "design" and self.read_details:
            main = flow.s["active"]
            main["launched"] = True
            flow.attach(worker, "sa-" + secrets.token_hex(6), "fixture", "local")
            packet = flow.ready(worker["job"], assignment)
            assert "test_examples" in packet["details_available"]
            cursor = 0
            while cursor is not None:
                p = flow.access.call({"op": "details", "offset": cursor})
                cursor = p["next"]
            assert not flow.access.missing("test_examples")
            worker["terminal"] = "SUCCEEDED"
            main["terminal"] = True
            return json.dumps(self.answers["design"])
        return super().run(flow, assignment, worker)


def main():
    home = Path.home() / ".hermes"
    home.mkdir()
    db = Store(home)
    folder = Path.home() / "Documents" / "Sample"
    folder.mkdir(parents=True)
    (folder / "main.py").write_text(WRONG)

    def send(text, phase):
        msg = Flow(home, session, f).command(text)
        v, s = db.load(session)
        assert v and v["phase"] == phase, (session, v and v["phase"], msg[:540])
        assert not v.get("exported")
        return v

    def end(v):
        send("stop " + v["code"], "closed")

    for prefix, phase in (("autopilot", "design"), ("qa", "catchup"), ("diagnose", "diagnose")):
        session = "pause-" + prefix
        f = Interruptible()
        f.interrupt, f.instruction = "tests", "pause"
        v = send(
            prefix + " python " + GOAL + ("\nCopy from: " + str(folder) if prefix != "autopilot" else ""), phase
        )
        assert v["paused"] and "continue" in v["choices"] and not v["autopilot"] and not v["proof"]
        assert v["workers"][-1]["role"] == "tests"
        v = send(
            "continue " + v["code"], {"autopilot": "approval", "qa": "decision", "diagnose": "findings"}[prefix]
        )
        if prefix == "autopilot":
            assert not v["proof"] and "approve" in v["choices"]
        end(v)
    print(
        "PASS · pause after the test designer in edit, QA and diagnosis. Resuming cannot restore delegated approval."
    )
    for role in ("tests", "correct"):
        session = "stop-" + role
        f = Interruptible()
        f.interrupt, f.instruction = role, "stop"
        v = send("autopilot python " + GOAL, "hold")
        assert (Path(v["project"]) / "main.py").read_bytes() == b"\n" and v["workers"][-1]["role"] == role
        assert not still_running(db.root) and not any(w["role"] == "review" for w in v["workers"])
        end(v)
    print("PASS · a late stop from either helper prevented writes and the next worker")
    session = "pending"
    f = Interruptible()
    f.interrupt, f.instruction = "tests", "uncertain"
    v = send("autopilot python " + GOAL, "research")
    state = db.load(session)[1]
    assert v["choices"] == ["recover"] and assist.unconfirmed(state["active"]) and still_running(db.root)
    msg = Flow(home, session, f).command("recover " + v["code"])
    assert "original host" in msg and still_running(db.root), msg[:180]
    # Model a verified host exit using an unused PID only in this disposable home.
    state["active"]["pid"] = 2147483646
    db.save(session, v, state)
    v = send("recover " + v["code"], "hold")
    assert not still_running(db.root) and not v["proof"] and not v["autopilot"]
    end(v)
    print("PASS · unconfirmed helper kept the worker slot. Explicit recovery after host exit replayed no work.")
    for receive in (False, True):
        session = "pages-" + str(receive)
        f = Interruptible()
        f.read_details = receive
        f.answers["tests"] = dict(tests=[dict(CASES[0], args=[str(i) * 790], expect=0) for i in range(9)])
        v = send(("start" if receive else "autopilot") + " python " + GOAL, "approval")
        assert v["testPlanRead"] == receive and not v["proof"] and not v["autopilot"]
        assert bool(v["workers"][-1]["access"]["pendingEvidence"]) != receive
        end(v)
    print(
        "PASS · incomplete test pages held delegated approval. The reviewer can retrieve the full examples by paging."
    )
    assert (folder / "main.py").read_text() == WRONG


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="fb-consultations-") as d:
        os.environ["HOME"] = str(Path(d).resolve())
        main()
