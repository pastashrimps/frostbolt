"""Behavioral tests use only private temporary roots. Run python3 -IB tests/test_workflow.py."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]


def private_copy(dst):
    for module in ("bin", "lib"):
        shutil.copytree(HOME / module, dst / "frostbolt" / module)
    for name in ("iceblock", "tdd", "altertime", "grill-with-docs", "diagnosing-bugs"):
        loc = dst / "skills" / name
        loc.mkdir(parents=True)
        (loc / "SKILL.md").write_text("Test guide")
    return dst / "frostbolt/bin/frostbolt"


class Flow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.cli = private_copy(self.base)
        self.app = self.base / "app"
        self.app.mkdir()
        self.file = self.app / "feature.txt"
        self.file.write_text("original")
        self.number = 0

    def run_cli(self, *args, root=None, success=True):
        p = subprocess.run(
            [self.cli, "--root", root or self.app, *args], capture_output=True, timeout=15
        )
        self.assertEqual(p.returncode, 0 if success else 2, p.stderr.decode())
        x = json.loads(p.stdout if success else p.stderr)
        if not success:
            self.assertTrue(x["hold"])
        return x

    def begin(self, *args, via="chat", **kw):
        s = self.run_cli("begin", "--via", via, "--goal", "Add a feature", *args, **kw)
        if "id" in s:
            self.sid = s["id"]
        return s

    def claim(self, role, skill=None):
        result = self.run_cli("claim", self.sid)
        work = result["assignment"]
        self.assertEqual((work["role"], work["skill"]), (role, skill))
        self.ticket = result["ticket"]
        return work

    def finish(self, *args, note="record", worker=None, **kw):
        self.number += 1
        self.state = self.run_cli(
            "finish",
            self.sid,
            self.ticket,
            "--note",
            note,
            "--worker",
            worker or f"worker-{self.number}",
            *args,
            **kw,
        )
        return self.state

    def choose(self, action, **kw):
        self.state = self.run_cli(
            "decide", self.sid, self.state["gate"], action, "--note", "owner choice", **kw
        )
        return self.state

    def ready(self, *args):
        self.begin(*args)
        self.claim("catchup", "altertime")
        self.finish(note="source: feature.txt")
        self.claim("research")
        self.finish(note="Test public output, preserve zero.")
        self.claim("design")
        self.finish(note="Add a disconfirming example.")
        self.assertEqual(self.state["phase"], "approval")

    def test_manual_default_and_chat_scope(self):
        self.assertFalse(self.run_cli("project", "status")["enabled"])
        self.begin(via="project", success=False)
        self.ready()
        self.assertFalse(self.run_cli("project", "status")["enabled"])
        self.assertEqual(list(self.app.iterdir()), [self.file])
        other = self.base / "clone"
        shutil.copytree(self.app, other)
        self.run_cli("status", self.sid, root=other, success=False)
        self.assertFalse(self.run_cli("brief", root=other)["current"])

    def test_reversible_opt_in_and_clone(self):
        guide = self.app / "AGENTS.md"
        original = b"# Team\r\nKeep test files.\r\n"
        guide.write_bytes(original)
        self.run_cli("project", "on")
        once = guide.read_bytes()
        self.run_cli("project", "on")
        self.assertEqual(guide.read_bytes(), once)
        self.begin(via="project")
        sid = self.sid
        other = self.base / "clone"
        shutil.copytree(self.app, other)
        self.assertFalse(self.run_cli("project", "status", root=other)["enabled"])
        self.begin(via="project", root=other, success=False)
        guide.write_bytes(once + b"More team edits")
        self.run_cli("project", "off")
        self.assertEqual(guide.read_bytes(), original + b"More team edits")
        self.run_cli("project", "on")
        self.assertEqual(self.run_cli("status", sid)["phase"], "closed")
        self.run_cli("claim", sid, success=False)

    def test_project_activation_creates_only_managed_note(self):
        self.run_cli("project", "on")
        self.begin(via="project")
        self.run_cli("project", "off")
        self.assertEqual(list(self.app.iterdir()), [self.file])
        guide = self.app / "AGENTS.md"
        guide.symlink_to(self.file)
        self.run_cli("project", "on", success=False)
        self.assertEqual(self.file.read_text(), "original")

    def test_owner_gates_and_minimal_handoffs(self):
        self.ready()
        old = self.state["gate"]
        self.run_cli("claim", self.sid, success=False)
        self.choose("approve")
        self.run_cli("decide", self.sid, old, "approve", "--note", "again", success=False)
        work = self.claim("build", "tdd")
        self.assertNotIn("brief", work["inputs"])
        self.file.write_text("candidate")
        self.finish("--changes", "feature.txt", note="My unsupported conclusion", worker="Builder")
        qa = self.claim("review", "iceblock")
        self.assertNotIn("unsupported", json.dumps(qa))
        self.finish(worker="Builder", success=False)
        final = self.finish(note="Claim is covered according to builder")
        self.assertEqual(final["result"]["outcome"], "UNTESTED")
        self.assertNotIn("repair", final["choices"])
        self.run_cli("claim", self.sid, success=False)
        self.choose("diagnose")
        self.claim("diagnose", "diagnosing-bugs")
        self.finish()
        self.assertEqual(self.state["phase"], "findings")
        self.run_cli("claim", self.sid, success=False)
        self.choose("stop")
        self.assertEqual(self.state["phase"], "closed")

    def test_clarify_only_if_needed(self):
        self.run_cli("brief", "--note", "Act only on feature.txt.")
        self.begin("--unclear")
        self.assertIn("question", self.claim("research", "grill-with-docs")["duty"])
        self.finish("--result", "ask", note="Which behavior?")
        self.run_cli("claim", self.sid, success=False)
        self.choose("answer")
        q = self.claim("research", "grill-with-docs")
        self.assertIn("owner choice", q["inputs"]["answer"])
        self.finish()
        self.claim("design")
        self.finish("--result", "revise")
        self.assertNotIn("approve", self.state["choices"])
        self.choose("revise")
        self.assertEqual(self.state["phase"], "research")
        self.assertEqual(self.state["round"], 2)

    def test_recover_only_stale_brief(self):
        self.run_cli("brief", "--note", "current")
        self.assertEqual(self.begin()["phase"], "research")
        self.file.write_text("changed")
        self.assertEqual(self.begin()["phase"], "catchup")
        self.assertFalse(self.run_cli("brief")["current"])

    def test_one_slot_and_cancellation(self):
        self.begin()
        self.claim("catchup", "altertime")
        sid = self.sid
        self.run_cli("claim", sid, success=False)
        self.assertEqual(self.run_cli("recover")["id"], sid)
        other = self.base / "other"
        other.mkdir()
        self.assertFalse(self.run_cli("recover", root=other)["open_worker"])
        self.begin()
        self.run_cli("claim", self.sid, success=False)
        self.run_cli("cancel", sid, "--note", "interrupted", success=False)
        self.run_cli("cancel", sid, "--stopped-ticket", self.ticket, "--note", "confirmed stopped")
        self.claim("catchup", "altertime")

    def test_drift_at_approval(self):
        self.ready()
        self.file.write_text("user changed")
        self.assertEqual(self.choose("approve")["phase"], "hold")
        self.run_cli("claim", self.sid, success=False)
        self.assertEqual(self.choose("revise")["phase"], "catchup")

    def test_cancel_after_project_marker_is_removed(self):
        self.run_cli("project", "on")
        self.begin(via="project")
        self.claim("catchup", "altertime")
        (self.app / "AGENTS.md").unlink()
        self.run_cli("status", self.sid, success=False)
        self.run_cli("cancel", self.sid, "--note", "worker stopped", "--stopped-ticket", self.ticket)
        self.assertFalse(self.run_cli("recover")["open_worker"])

    def test_drift_during_independent_review(self):
        self.run_cli("brief", "--note", "current")
        self.begin("--kind", "qa")
        self.claim("review", "iceblock")
        (self.app / "leak").touch()
        r = self.finish()
        self.assertEqual((r["phase"], r["result"]["outcome"]), ("hold", "INCONCLUSIVE"))

    def test_git_worktree_staged_and_untracked(self):
        subprocess.run(["git", "init", "-q", self.app], check=True)
        subprocess.run(["git", "-C", self.app, "add", "feature.txt"], check=True)
        sub = self.app / "src"
        sub.mkdir()
        self.run_cli("brief", "--note", "current", root=sub)
        self.assertTrue(self.run_cli("brief")["current"])
        self.file.write_text("edited")
        self.assertFalse(self.run_cli("brief")["current"])
        self.ready()
        self.choose("approve")
        (sub / "new.txt").touch()
        self.assertEqual(self.run_cli("claim", self.sid)["phase"], "hold")

    def test_plan_and_untestable_change(self):
        self.ready("--kind", "plan")
        self.assertNotIn("approve", self.state["choices"])
        self.choose("accept-plan")
        self.assertEqual(self.state["phase"], "closed")
        self.begin("--no-tdd")
        self.claim("research")
        self.finish()
        self.claim("design")
        self.finish()
        self.choose("approve")
        self.claim("build")

    def test_missing_guide_preserves_stage(self):
        self.begin()
        (self.base / "skills/altertime/SKILL.md").unlink()
        self.run_cli("claim", self.sid, success=False)
        self.assertEqual(self.run_cli("status", self.sid)["phase"], "catchup")

    def test_forged_or_old_receipts(self):
        self.run_cli("brief", "--note", "current")
        self.begin("--kind", "qa", "--feature", "demo")
        self.claim("review", "iceblock")
        self.finish("--seal", "false", "--run", "fake", success=False)
        s = self.finish("--seal", "f" * 64, "--run", "20010101T000000.000000Z-" + "0" * 16)
        self.assertEqual(s["result"]["outcome"], "INCONCLUSIVE")
        self.assertFalse(s["result"]["complete"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
