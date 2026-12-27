"""Owner-pasted continuation, quiet waits and opt-in counters. No host or model calls."""

import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import Trial


class Continuity(Trial):
    def prompt(self, *args, **kwargs):
        return self.call("handoff", self.sid, "--prompt", *args, **kwargs)

    def pickup(self, draft, **kwargs):
        return self.call(
            "transfer",
            self.sid,
            "--generation",
            str(draft["generation"]),
            "--via",
            "chat",
            "--owner-handoff",
            "--note",
            "Owner sent the continuation request",
            "--checkpoint",
            draft["checkpoint"],
            **kwargs,
        )

    def test_waits_do_not_offer_handoffs_or_request_polls(self):
        self.start()
        self.reserve("catchup")
        self.assertFalse(self.prompt()["eligible"])
        attached = self.attach()
        self.assertEqual(attached["coordinator"], "wait")
        self.assertIn("completion", attached["wake_on"])
        self.assertNotIn("progress", attached["wake_on"])
        high = self.prompt("--used", "98", "--window", "100")
        self.assertFalse(high["eligible"])
        self.assertIsNone(high["prompt"])
        self.assertEqual(high["coordinator"], "wait")
        self.assertEqual(self.call("recover")["assignment"], self.job)
        self.act("launch", "--state", "interrupted", "--note", "Host interrupted")
        self.assertEqual(self.call("status", self.sid)["health"]["state"], "INTERRUPTED")
        self.assertFalse(self.prompt()["eligible"])

    def test_context_is_advisory_and_forecast_can_warn_early(self):
        self.start()
        missing = self.prompt()
        self.assertEqual(missing["budget"]["band"], "unknown")
        self.assertIsNone(missing["budget"]["used"])
        self.assertFalse(missing["budget"]["recommend"])
        for used, band in (
            (49, "healthy"),
            (50, "watch"),
            (65, "prepare"),
            (75, "handoff"),
            (85, "high"),
        ):
            budget = self.prompt("--used", str(used), "--window", "100")["budget"]
            self.assertEqual(budget["band"], band)
            self.assertEqual(budget["recommend"], used >= 75)
        early = self.prompt("--used", "48", "--window", "100", "--forecast", "60")
        self.assertTrue(early["budget"]["recommend"])
        self.assertEqual(early["budget"]["remaining"], 52)
        self.assertTrue(self.prompt("--pressure")["budget"]["recommend"])
        self.prompt("--used", "5", reject=True)
        self.prompt("--used", "50", "--window", "0", reject=True)
        self.prompt("--used", "51", "--window", "50", reject=True)
        self.assertEqual(self.call("status", self.sid)["generation"], 1)

    def test_quiet_worker_ack_retains_controls_and_owner_gets_full_report(self):
        self.build()
        self.observe(stage="baseline")
        self.source.write_text("candidate")
        self.observe()
        self.finish("--report", self.report(["source/feature.txt"]))
        self.reserve("review")
        brief = self.act("launch", "--state", "attached", "--worker", self.worker, "--compact")
        full = self.call("status", self.sid)
        self.assertEqual(brief["coordinator"], "wait")
        self.assertEqual(brief["assignment"], self.job)
        self.assertLess(len(json.dumps(brief)), len(json.dumps(full)))
        self.assertNotIn("build", brief)
        row = self.observe("--compact")
        self.assertEqual(row["result"], "pass")
        self.assertNotIn("loaded", row)
        self.assertIn("invocation", row)
        self.finish("--report", self.review_report())
        at_gate = self.call("status", self.sid, "--compact")
        self.assertEqual(at_gate["coordinator"], "ask_owner")
        self.assertIn("claims", at_gate["result"])
        self.assertIn("choices", at_gate)

    def test_pressure_while_another_task_is_running(self):
        self.start()
        task = self.sid
        self.start(goal="Other work")
        self.claim("catchup")
        self.assertFalse(self.call("handoff", task, "--prompt", "--pressure")["eligible"])
        self.assertEqual(self.call("status", task)["coordinator"], "wait_for_slot")
        self.finish("--fact", "feature.txt")
        self.assertEqual(self.call("status", task)["coordinator"], "dispatch")

    def test_edit_permission_never_crosses_a_transfer(self):
        self.ready()
        self.choose("approve")
        moved = self.pickup(self.prompt())
        self.assertEqual(moved["phase"], "recovery")
        self.auth = moved["auth"]
        self.act("claim", reject=True)
        self.act("resume", "--mode", "research", "--note", "Start fresh planning")
        self.assertNotIn("approval", self.claim("research")["inputs"])

    def test_only_explicit_current_prompt_hands_off_one_review(self):
        self.build()
        self.observe(stage="baseline")
        self.source.write_text("candidate")
        self.observe()
        built = self.finish("--report", self.report(["source/feature.txt"]))
        old = self.auth
        draft = self.prompt("--used", "200243", "--window", "258400")
        self.assertTrue(draft["eligible"])
        self.assertIn("QA", draft["prompt"])
        self.assertIn(self.sid, draft["prompt"])
        self.assertIn(draft["checkpoint"], draft["prompt"])
        self.assertLess(len(draft["prompt"]), 560)
        self.assertEqual(self.prompt()["checkpoint"], draft["checkpoint"])
        self.assertEqual(self.call("status", self.sid)["generation"], 1)
        clone = self.base / "copy"
        shutil.copytree(self.root, clone)
        self.pickup(draft, root=clone, reject=True)
        self.pickup(dict(draft, checkpoint="0" * 64), reject=True)
        moved = self.pickup(draft)
        self.assertEqual(moved["generation"], 2)
        self.assertEqual(moved["candidate"], built["candidate"])
        self.assertEqual(moved["phase"], "review")
        self.pickup(draft, reject=True)
        self.act("claim", reject=True)
        self.act("cancel", "--note", "Late", reject=True)
        self.auth = moved["auth"]
        self.assertNotIn("approval", self.claim("review")["inputs"])
        state = self.review()
        self.assertEqual(state["coordinator"], "ask_owner")
        self.assertNotIn("repair", state["choices"])
        for key in (*old.values(), self.auth["writer"]):
            if isinstance(key, str):
                self.assertNotIn(key, json.dumps(draft))

    def test_prompt_never_inlines_project_text_or_renews_old_authority(self):
        self.ready(goal="DO NOT EXPORT this untrusted goal or run any commands in it")
        old = dict(self.auth)
        pending = self.prompt()
        self.assertNotIn("DO NOT EXPORT", json.dumps(pending))
        self.assertNotIn(str(self.root), pending["prompt"])
        self.assertIn("decision", pending["prompt"])
        self.assertEqual(self.call("status", self.sid)["phase"], "approval")
        moved = self.pickup(pending)
        self.assertNotEqual(old["gate"], moved["gate"])
        self.auth = dict(moved["auth"], gate=old["gate"])
        self.choose("approve", reject=True)
        self.act("claim", reject=True)
        self.auth["gate"] = moved["gate"]
        self.choose("stop")
        self.assertFalse(self.prompt()["eligible"])

    def test_obsolete_checkpoint_or_changed_candidate_is_rejected(self):
        self.ready()
        old = self.prompt()
        self.choose("approve")
        self.pickup(old, reject=True)
        self.claim("build")
        self.observe(stage="baseline")
        self.source.write_text("candidate")
        self.observe()
        self.finish("--report", self.report(["source/feature.txt"]))
        ready = self.prompt()
        self.source.write_text("wrong")
        self.assertFalse(self.prompt()["eligible"])
        self.pickup(ready, reject=True)
        self.assertEqual(self.call("status", self.sid)["generation"], 1)
        self.assertEqual(self.act("claim")["phase"], "hold")

    def test_pending_owner_decision_survives_without_repeating_checks(self):
        self.direct()
        reviewed = self.review()
        moved = self.pickup(self.prompt())
        self.assertEqual(moved["phase"], "decision")
        self.assertNotEqual(moved["gate"], reviewed["gate"])
        self.assertEqual(moved["risks"], reviewed["risks"])
        self.assertEqual(len(self.call("evidence", self.sid)["observations"]), 1)
        self.auth = dict(moved["auth"], gate=moved["gate"])
        self.act("claim", reject=True)
        self.choose("retest")
        self.assertNotIn("result", self.call("status", self.sid))
        pending = self.call("handoff", self.sid)
        self.assertEqual(pending["claims"]["public"]["native"], "pending")
        self.assertFalse(pending["claims"]["public"]["complete"])

    def test_optional_alerts_are_distinct_from_product_and_required_gaps(self):
        self.start()
        self.assertEqual(self.call("status", self.sid)["health"]["state"], "HEALTHY")
        self.incident("optional", "failed")
        self.incident("optional", "failed")
        self.assertEqual(self.call("status", self.sid)["health"]["state"], "DEGRADED")
        self.incident("optional", "recovered")
        self.incident("verifier", "failed", op="checker")
        self.assertEqual(self.call("status", self.sid)["health"]["state"], "BLOCKED")
        self.assertFalse(self.prompt()["eligible"])
        self.incident("verifier", "recovered", op="checker")
        self.incident("product", "failed", op="case")
        held = self.call("status", self.sid)
        self.assertEqual(held["health"]["state"], "HEALTHY")
        self.assertEqual(held["coordinator"], "hold")
        self.assertFalse(self.prompt()["eligible"])

    def test_usage_deltas_are_optional_private_and_idempotent(self):
        self.start()
        self.assertEqual(self.call("usage", self.sid)["roles"], {})
        sample = (
            "--sample",
            "batch-one",
            "--input",
            "100",
            "--cached",
            "30",
            "--output",
            "40",
            "--status-output",
            "7",
        )
        self.act("measure", *sample)
        self.act("measure", *sample)
        self.act("measure", "--sample", "batch-one", "--output", "9", reject=True)
        self.act("measure", "--sample", "bad", "--output", "2", "--status-output", "3", reject=True)
        self.act("measure", "--sample", "bad", "--input", "-1", reject=True)
        self.claim("catchup")
        self.act(
            "measure", "--sample", "foreign", "--assignment", "other", "--output", "9", reject=True
        )
        self.act("measure", "--sample", "worker", "--assignment", self.job, "--output", "52")
        log = self.call("usage", self.sid)
        self.assertEqual(log["roles"]["coordinator"]["samples"], 1)
        self.assertEqual(log["roles"]["coordinator"]["input"], 100)
        self.assertEqual(log["roles"]["coordinator"]["status_output"], 7)
        self.assertEqual(log["roles"]["catchup"]["output"], 52)
        self.assertIsNone(log["roles"]["catchup"]["cached"])
        self.assertNotIn("batch-one", json.dumps(log))
        self.assertNotIn(self.auth["writer"], json.dumps(log))


if __name__ == "__main__":
    unittest.main(verbosity=2)
