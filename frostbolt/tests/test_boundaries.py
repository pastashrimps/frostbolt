"""Regression cases from the first 0.6 review, using only temporary checkouts."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import Trial


class Boundaries(Trial):
    def test_lost_capture_cannot_be_restored_into_same_review(self):
        self.source.write_text("print('candidate', end='')")
        self.direct(proposal=self.external_proposal())
        capture = self.external("candidate")
        self.observe("--record", capture)
        report = self.review_report()
        moved = capture.parent.rename(self.base / "away")
        held = self.finish("--report", report)
        self.assertEqual(held["phase"], "hold")
        self.assertIn("invalid", self.call("status", self.sid))
        moved.rename(capture.parent)
        self.finish("--report", report, reject=True)
        self.choose("accept", reject=True)
        self.choose("retest", "--reconcile")
        self.claim("review")
        self.observe("--record", self.external("candidate"))
        self.assertEqual(self.finish("--report", self.review_report())["phase"], "decision")

    def test_lost_capture_blocks_build_after_restore(self):
        self.source.write_text("print('old')")
        self.build(proposal=self.external_proposal())
        self.observe("--record", self.external("baseline"), stage="baseline")
        self.source.write_text("print('candidate', end='')")
        capture = self.external("candidate")
        self.observe("--record", capture)
        moved = capture.parent.rename(self.base / "away")
        report = self.report(["source/feature.txt"])
        self.assertEqual(self.finish("--report", report)["phase"], "hold")
        moved.rename(capture.parent)
        self.finish("--report", report, reject=True)
        self.act("claim", reject=True)

    def staged(self, staged_source, staged_test, desired):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

        git("init", "--quiet")
        git("add", "feature.txt")
        reference = self.base / "approved"
        reference.write_text("assert output == 'candidate'")
        changes = ["source/feature.txt", "source/test_value.py"]
        self.build(
            scope=self.scope(changes=changes),
            proposal=self.proposal(new_tests={changes[1]: str(reference)}),
        )
        test = self.root / "test_value.py"
        test.write_text(reference.read_text())
        self.observe(stage="baseline")
        self.source.write_text(staged_source)
        test.write_text(staged_test)
        git("add", "feature.txt", "test_value.py")
        self.source.write_text("candidate")
        test.write_text(reference.read_text())
        self.assertEqual(self.observe()["result"], "pass")
        result = self.finish("--report", self.report(changes))
        self.assertEqual(result["phase"], desired)
        if desired == "hold":
            self.assertIn("staged", result["reason"].lower())

    def test_staged_weaker_assertion(self):
        self.staged("candidate", "assert True", "hold")

    def test_staged_wrong_bytes(self):
        self.staged("incorrect", "assert output == 'candidate'", "hold")

    def test_staged_match(self):
        self.staged("candidate", "assert output == 'candidate'", "review")

    def test_interrupted_builder_is_still_a_builder(self):
        self.build()
        worker = self.worker
        self.observe(stage="baseline")
        self.source.write_text("candidate")
        self.observe()
        self.act("launch", "--state", "interrupted", "--note", "Lost connection")
        self.act("reconcile", "--assignment", self.job, "--state", "stopped", "--note", "Stopped")
        self.start("--kind", "qa", "--proposal", self.proposal(), scope=self.scope(changes=[]))
        self.claim("catchup")
        self.finish("--fact", "feature.txt")
        self.reserve("review", worker)
        self.attach(reject=True)
        self.assertTrue(self.call("recover")["open_worker"])

    def test_narrow_package_keeps_builder_identity(self):
        package = self.base / "delivery"
        package.mkdir()
        single = package / "program"
        single.write_text("original")
        self.build(
            scope=self.scope(package=str(package), changes=["package/program"]),
            proposal=self.proposal(target="package/program"),
        )
        worker = self.worker
        self.observe(stage="baseline")
        single.write_text("candidate")
        self.observe()
        self.finish("--report", self.report(["package/program"]))
        self.root = self.base / "different-project"
        self.root.mkdir()
        (self.root / "feature.txt").write_text("Other source")
        self.start(
            "--kind",
            "qa",
            "--proposal",
            self.proposal(target="package"),
            scope=self.scope(package=str(single), changes=[]),
        )
        self.claim("catchup")
        self.finish("--fact", "feature.txt")
        self.reserve("review", worker)
        self.attach("--label", "Independent", reject=True)

    def test_illustration_waiver_cannot_excuse_build(self):
        spec = json.loads(self.proposal().read_text())
        spec["claims"][0]["alternative"] = {
            "kind": "untestable",
            "reason": "Visual comparison",
            "method": "Inspect artwork",
        }
        spec["checks"].append(dict(spec["checks"][0], id="compile", category="build"))
        self.build(proposal=self.write("proposal.json", spec))
        self.source.write_text("candidate")
        report = self.report(["source/feature.txt"], skips={"read": "visual", "compile": "missing"})
        self.finish("--report", report, reject=True)
        self.assertTrue(self.call("recover")["open_worker"])

    def test_named_build_waiver_only_applies_to_one_phase(self):
        spec = json.loads(self.proposal().read_text())
        spec["claims"][0]["alternative"] = {
            "kind": "untestable",
            "reason": "Manual",
            "method": "Inspect illustration",
            "check": "read",
            "stage": "build",
        }
        self.build(proposal=self.write("proposal.json", spec))
        self.source.write_text("candidate")
        skip = {"read": "Manual illustration check"}
        self.finish("--report", self.report(["source/feature.txt"], skips=skip))
        self.claim("review")
        self.finish("--report", self.review_report(skips=skip), reject=True)
        result = self.review()
        self.assertEqual(result["result"]["claims"]["public"]["native"], "open")

    def test_wrong_first_increment_cannot_become_the_next_baseline(self):
        other = self.root / "second"
        other.write_text("old")
        spec = json.loads(self.proposal().read_text())
        spec["checks"].append(dict(spec["checks"][0], id="second", target="source/second"))
        self.build(
            proposal=self.write("proposal.json", spec),
            scope=self.scope(changes=["source/feature.txt", "source/second"]),
        )
        self.observe(stage="baseline")
        self.source.write_text("still wrong")
        self.assertEqual(self.observe()["result"], "fail")
        self.observe(stage="baseline", check="second", reject=True)
        self.source.write_text("candidate")
        self.observe(reject=True)

    def test_successive_tdd_increments_and_final_revalidation(self):
        second = self.root / "next"
        second.write_text("old")
        expected = self.base / "next-oracle"
        expected.write_text("fixed")
        spec = json.loads(self.proposal().read_text())
        spec["claims"].append(dict(spec["claims"][0], id="next", expectation=str(expected)))
        spec["checks"].append(
            dict(spec["checks"][0], id="next", claim="next", target="source/next")
        )
        changed = ["source/feature.txt", "source/next"]
        self.build(proposal=self.write("proposal.json", spec), scope=self.scope(changes=changed))
        red = self.observe(stage="baseline")
        self.source.write_text("candidate")
        green = self.observe()
        self.observe(reject=True)
        red2 = self.observe(stage="baseline", check="next")
        self.assertEqual(red["baseline"], red2["baseline"])
        self.assertEqual(green["subject"], red2["subject"])
        second.write_text("fixed")
        self.observe(check="next")
        self.finish("--report", self.report(changed), reject=True)
        refresh = self.observe()
        self.assertNotEqual(green["subject"], refresh["subject"])
        self.observe(reject=True)
        state = self.finish("--report", self.report(changed))
        self.assertEqual(state["phase"], "review")
        self.assertEqual(len(state["build"]["observations"]), 5)
        self.assertEqual(len(self.call("evidence", self.sid, "--check", "read")["observations"]), 3)

    def test_removed_opt_in_allows_only_explicit_stop_recovery(self):
        self.call("project", "on")
        info = self.call("begin", "--via", "project", "--goal", "Test", "--scope", self.scope())
        self.sid, self.auth = info["id"], info["auth"]
        self.claim("catchup")
        (self.root / "AGENTS.md").unlink()
        self.call("status", self.sid, reject=True)
        old = self.auth
        self.auth = self.transfer()["auth"]
        self.assertTrue(self.call("recover")["global_busy"])
        self.call("cancel", self.sid, "--note", "Stale", auth=old, reject=True)
        self.act("resume", "--mode", "research", "--note", "Blocked", reject=True)
        self.act("reconcile", "--assignment", self.job, "--state", "stopped", "--note", "Stopped")
        self.assertFalse(self.call("recover")["global_busy"])
        self.act("resume", "--mode", "research", "--note", "Still blocked", reject=True)
        self.assertFalse(self.call("project", "status")["enabled"])
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.act("cancel", "--note", "Hold here")


if __name__ == "__main__":
    unittest.main(verbosity=2)
