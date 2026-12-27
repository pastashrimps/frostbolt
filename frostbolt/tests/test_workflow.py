"""Behavioral tests use only private temporary roots. Run python3 -IB tests/test_workflow.py."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import Trial


class Flow(Trial):
    def setUp(self):
        super().setUp()
        self.app, self.file = self.root, self.source
        self.auth = {}

    def run_cli(self, *args, root=None, success=True):
        return self.call(*args, root=root, auth=self.auth, reject=not success)

    def begin(self, *args, via="chat", **kw):
        s = self.run_cli(
            "begin", "--via", via, "--goal", "Add a feature", "--scope", self.scope(), *args, **kw
        )
        if "id" in s:
            self.sid, self.auth = s["id"], s["auth"]
        return s

    def claim(self, role, skill=None, worker=None):
        work = super().claim(role, worker)
        self.assertEqual((work["role"], work["skill"]), (role, skill))
        return work

    def finish(self, *args, note="record", **kw):
        self.state = super().finish(*args, note=note, **kw)
        return self.state

    def choose(self, action):
        flags = (
            ("--revision", self.write("revision", {"goal": "Revised request", "replace": {}}))
            if action == "revise"
            else ()
        )
        self.state = super().choose(action, *flags, note="owner choice")
        return self.state

    def remember(self, **kw):
        self.begin(**kw)
        self.claim("catchup", "altertime")
        self.finish("--fact", "feature.txt", note="source: feature.txt")

    def ready(self, *args):
        self.begin(*args)
        self.claim("catchup", "altertime")
        self.finish("--fact", "feature.txt", note="source: feature.txt")
        self.claim("research")
        self.finish("--proposal", self.proposal(), note="Test public output, preserve zero.")
        self.claim("design")
        self.finish("--counterexample", "Constant output", note="Add a disconfirming example.")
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
        old = dict(self.auth)
        self.run_cli("claim", self.sid, success=False)
        self.choose("approve")
        self.call("decide", self.sid, "approve", "--note", "again", auth=old, reject=True)
        work = self.claim("build", "tdd", worker="Builder")
        self.assertNotIn("brief", work["inputs"])
        self.observe(stage="baseline")
        self.file.write_text("candidate")
        self.observe()
        self.finish(
            "--report", self.report(["source/feature.txt"]), note="My unsupported conclusion"
        )
        qa = self.claim("review", "iceblock")
        self.assertNotIn("unsupported", json.dumps(qa))
        self.act("finish", "--worker", "Builder", "--note", "bad worker", reject=True)
        self.observe()
        final = self.finish(
            "--report", self.review_report(), note="Claim is covered according to builder"
        )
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
        self.remember()
        self.begin("--unclear")
        self.assertIn("question", self.claim("research", "grill-with-docs")["duty"])
        self.finish("--result", "ask", note="Which behavior?")
        self.run_cli("claim", self.sid, success=False)
        self.choose("answer")
        q = self.claim("research", "grill-with-docs")
        self.assertIn("owner choice", q["inputs"]["answer"])
        self.finish("--proposal", self.proposal())
        self.claim("design")
        self.finish("--result", "revise")
        self.assertNotIn("approve", self.state["choices"])
        self.choose("revise")
        self.assertEqual(self.state["phase"], "research")
        self.assertEqual(self.state["round"], 2)

    def test_recover_only_stale_brief(self):
        self.remember()
        self.assertEqual(self.begin()["phase"], "research")
        self.file.write_text("changed")
        self.assertEqual(self.begin()["phase"], "catchup")
        self.assertFalse(self.run_cli("brief")["current"])

    def test_one_slot_and_cancellation(self):
        self.begin()
        self.claim("catchup", "altertime")
        sid, old = self.sid, self.auth
        self.run_cli("claim", sid, success=False)
        self.assertEqual(self.run_cli("recover")["id"], sid)
        other = self.base / "other"
        other.mkdir()
        self.assertFalse(self.run_cli("recover", root=other)["open_worker"])
        self.begin()
        self.run_cli("claim", self.sid, success=False)
        self.call("cancel", sid, "--note", "interrupted", auth=old, reject=True)
        self.call(
            "reconcile",
            sid,
            "--assignment",
            self.job,
            "--state",
            "stopped",
            "--note",
            "confirmed stopped",
            auth=old,
        )
        self.call("cancel", sid, "--note", "cancel", auth=old)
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
        self.act(
            "reconcile",
            "--assignment",
            self.job,
            "--state",
            "stopped",
            "--note",
            "confirmed stopped",
        )
        self.run_cli("cancel", self.sid, "--note", "worker stopped")
        self.assertFalse(self.run_cli("recover")["open_worker"])

    def test_drift_during_independent_review(self):
        self.remember()
        self.begin("--kind", "qa", "--proposal", self.proposal())
        self.claim("review", "iceblock")
        (self.app / "leak").touch()
        r = self.finish()
        self.assertEqual((r["phase"], r["result"]["outcome"]), ("hold", "INCONCLUSIVE"))

    def test_git_worktree_staged_and_untracked(self):
        subprocess.run(["git", "init", "-q", self.app], check=True)
        subprocess.run(["git", "-C", self.app, "add", "feature.txt"], check=True)
        sub = self.app / "src"
        sub.mkdir()
        self.remember(root=sub)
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
        self.begin("--no-tdd", success=False)
        self.begin()
        self.claim("research")
        proposal = self.proposal()
        spec = json.loads(proposal.read_text())
        spec["claims"][0]["alternative"] = {
            "kind": "untestable",
            "reason": "Manual visual comparison",
            "method": "Independent comparison with the original drawing",
        }
        self.finish("--proposal", self.write("proposal.json", spec))
        self.claim("design")
        self.finish("--counterexample", "Missing label")
        self.choose("approve")
        self.claim("build")

    def test_missing_guide_preserves_stage(self):
        self.begin()
        (self.base / "skills/altertime/SKILL.md").unlink()
        self.run_cli("claim", self.sid, success=False)
        self.assertEqual(self.run_cli("status", self.sid)["phase"], "catchup")

    def test_forged_or_old_receipts(self):
        self.remember()
        self.begin("--kind", "qa", "--proposal", self.proposal(feature="demo"))
        self.claim("review", "iceblock")
        self.observe()
        self.finish(
            "--report",
            self.review_report(receipts={"public": {"run": "fake", "seal": "false"}}),
            reject=True,
        )
        old = {"seal": "f" * 64, "run": "20010101T000000.000000Z-" + "0" * 16}
        s = self.finish("--report", self.review_report(receipts={"public": old}))
        self.assertEqual(s["result"]["outcome"], "INCONCLUSIVE")
        self.assertFalse(s["result"]["complete"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
