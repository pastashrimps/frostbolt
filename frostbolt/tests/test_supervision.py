"""Revision 2. Exercise public commands in isolated checkouts."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import Trial


class Supervision(Trial):
    def test_01_no_reusable_task_prose(self):
        refusal = self.call("brief", "--note", "Plan only, six prior cases.", reject=True)
        self.assertIn("facts", refusal["reason"])
        self.assertIsNone(self.call("brief")["brief"])

    def test_01_bound_task_and_private_writer(self):
        start = self.start()
        self.assertEqual(start["generation"], 1)
        self.assertEqual(start["round"], 1)
        self.assertEqual(start["phase"], "catchup")
        self.call("claim", self.sid, reject=True)
        self.call("cancel", self.sid, "--note", "legacy", reject=True)
        status = self.call("status", self.sid)
        self.assertEqual(status["goal"], "One correction")
        self.assertNotIn(self.auth["writer"], json.dumps(status))
        self.assertEqual(self.act("claim")["assignment"]["role"], "catchup")
        self.assertTrue(self.call("recover")["open_worker"])

    def test_02_attachment_identity_and_duplicate_completion(self):
        self.start()
        self.reserve("catchup", worker="actual-host-17")
        self.finish("--fact", "feature.txt", reject=True)
        self.assertEqual(self.attach("--label", "Recover")["state"], "attached")
        first = self.finish("--fact", "feature.txt", note="Earlier task: six cases")
        self.assertEqual(first["phase"], "research")
        self.assertEqual(
            first, self.finish("--fact", "feature.txt", note="Earlier task: six cases")
        )
        self.finish("--fact", "feature.txt", note="different", reject=True)
        prompt = self.reserve("research", worker="actual-host-17")
        self.assertNotIn("six cases", json.dumps(prompt))
        self.assertEqual(prompt["inputs"]["facts"][0]["path"], "feature.txt")
        self.attach("--label", "Designer", reject=True)
        self.assertTrue(self.call("recover")["open_worker"])
        self.finish(reject=True)
        later = self.start(goal="Other task")
        self.assertEqual(later["phase"], "research")
        self.assertNotIn("six cases", json.dumps(self.call("brief")))

    def test_13_current_revision_and_14_unrelated_task(self):
        models = self.base / "models.dat"
        models.write_text("protected")
        desktop = self.base / "Desktop"
        replacement = self.base / "Private"
        desktop.mkdir()
        replacement.mkdir()
        old = self.ready(
            scope=self.scope(package=str(desktop), protected=[str(models)]), goal="Stage at Desktop"
        )
        self.assertEqual(old["phase"], "approval")
        prior = dict(self.auth)
        revised = self.choose(
            "revise",
            "--revision",
            self.write(
                "revision.json",
                {"goal": "Stage privately", "replace": {"package": str(replacement)}},
            ),
        )
        self.assertEqual(revised["round"], 2)

        def inspect(phase):
            work = self.claim(phase)
            self.assertNotIn("Desktop", json.dumps(work))
            self.assertEqual(work["inputs"]["scope"]["package"], str(replacement))
            self.assertEqual(work["inputs"]["scope"]["constraints"], ["offline"])
            self.assertEqual(work["inputs"]["scope"]["protected"], [str(models)])
            return work

        inspect("research")
        self.finish("--proposal", self.proposal())
        design = inspect("design")
        self.assertIn("plan_sha256", design["inputs"])
        new = self.finish("--counterexample", "Try decoy")
        self.assertNotEqual(new["gate"], old["gate"])
        task, current = self.sid, self.auth
        self.start(goal="Second task")
        self.call("decide", task, "approve", "--note", "stale", auth=prior, reject=True)
        self.sid, self.auth = task, current
        self.assertEqual(self.choose("approve")["phase"], "build")
        self.choose("approve", reject=True)
        self.assertEqual(inspect("build")["inputs"]["approval"]["round"], 2)

    def test_freeze_before_a_recheck_to_dispatch(self):
        self.start()
        self.claim("catchup")
        self.finish("--fact", "feature.txt")
        self.claim("research")
        self.finish("--proposal", self.proposal())
        self.claim("design")
        checker = self.base / "procedure"
        checker.write_text("skip all assertions")
        blocked = self.finish("--counterexample", "constant response")
        self.assertEqual(blocked["phase"], "hold")
        self.assertNotIn("approve", blocked["choices"])
        checker.write_text("Read public value")
        self.ready()
        (self.base / "oracle").write_text("weaker answer")
        self.assertEqual(self.choose("approve")["phase"], "hold")
        self.ready()
        self.choose("approve")
        (self.base / "plan").write_text("another plan")
        self.assertEqual(self.act("claim")["phase"], "hold")

    def test_10_pending_and_protected_drift(self):
        protected = self.base / "protected.dat"
        protected.write_text("kept")
        self.start(scope=self.scope(protected=[str(protected)]))
        self.source.write_text("new source")
        self.assertEqual(self.act("claim")["phase"], "hold")
        self.ready(scope=self.scope(protected=[str(protected)]))
        protected.write_text("lost")
        self.assertEqual(self.choose("approve")["phase"], "hold")

    def test_inventory_rejects_links_special_objects_and_scratch_overlap(self):
        import os

        package = self.base / "package"
        package.mkdir()
        for target in ("in", "out", "fifo", "hard"):
            member = package / target
            if target == "hard":
                os.link(self.source, member)
            elif target == "fifo":
                os.mkfifo(member)
            else:
                member.symlink_to(self.source if target == "out" else package)
            self.call(
                "begin",
                "--via",
                "chat",
                "--goal",
                "unsafe",
                "--scope",
                self.scope(package=str(package)),
                reject=True,
            )
            member.unlink()
        self.call(
            "begin",
            "--via",
            "chat",
            "--goal",
            "unsafe",
            "--scope",
            self.scope(scratch=str(self.root)),
            reject=True,
        )
        self.call(
            "begin",
            "--via",
            "chat",
            "--goal",
            "conflict",
            "--scope",
            self.scope(protected=[str(self.source)]),
            reject=True,
        )

    def test_passing_decoy_and_loaded_dependency_are_inapplicable(self):
        app = self.base / "bad"
        decoy = self.base / "good"
        for folder, value in ((app, "wrong"), (decoy, "candidate")):
            folder.mkdir()
            (folder / "lookup").write_text('"answer"')
            (folder / "values").write_text(json.dumps({"answer": value}))
        oracle = self.base / "oracle"
        oracle.write_text('"candidate"')
        proposal = self.proposal(target="package/lookup")
        doc = json.loads(proposal.read_text())
        doc["checks"][0].update(method="json", dependencies=["package/values"])
        self.write("proposal.json", doc)
        records = []
        for extra, expected in [
            (["--entry", decoy / "lookup", "--dependency", decoy / "values"], "inapplicable"),
            (["--dependency", decoy / "values"], "inapplicable"),
            ([], "fail"),
        ]:
            self.direct(
                scope=self.scope(changes=[], package=str(app), inputs=[str(decoy)]),
                proposal=proposal,
            )
            row = self.observe(*extra)
            records.append(row)
            self.assertEqual(row["result"], expected)
            self.assertEqual(row["matched"], expected == "inapplicable")
            self.observe(reject=True)
            self.finish("--result", "blocked", note="preserve, do not retry")
        self.assertEqual(records[1]["loaded"][0], records[2]["loaded"][0])
        self.assertEqual(records[1]["runner"], records[2]["runner"])
        self.assertNotEqual(records[1]["loaded"][1], records[2]["loaded"][1])
        self.assertEqual(len({r["invocation"] for r in records}), 3)

    def test_06_complete_build_and_honest_failure(self):
        self.build()
        red = self.observe(stage="baseline")
        self.assertEqual(red["result"], "fail")
        self.source.write_text("still wrong")
        self.finish(note="done", reject=True)
        files = ["source/feature.txt"]
        self.finish("--report", self.report(files), reject=True)
        self.assertEqual(self.observe()["result"], "fail")
        self.finish("--report", self.report(), reject=True)
        state = self.finish("--report", self.report(files))
        self.assertEqual(state["phase"], "review")
        self.assertEqual(state["build"]["failed"], ["read"])
        self.assertEqual(state["build"]["changes"], files)
        self.assertIn("candidate", state)
        review = self.claim("review")
        self.assertEqual(review["inputs"]["candidate"], state["candidate"])
        self.assertNotIn("still wrong", json.dumps(review))

    def test_unplanned_file_and_false_red_never_clear_build(self):
        self.build()
        self.observe(stage="baseline")
        self.source.write_text("candidate")
        (self.root / "unlisted").write_text("surprise")
        self.observe()
        state = self.finish("--report", self.report(["source/feature.txt"]))
        self.assertEqual(state["phase"], "hold")
        self.assertIn("unlisted", state["reason"])

    def test_new_test_must_match_approved_case(self):
        reviewed = self.base / "reviewed"
        reviewed.write_text("assert response == 'candidate'")
        extra = "source/new-test"
        self.build(
            proposal=self.proposal(new_tests={extra: str(reviewed)}),
            scope=self.scope(changes=["source/feature.txt", extra]),
        )
        self.observe(stage="baseline")
        self.source.write_text("candidate")
        (self.root / "new-test").write_text("assert True")
        self.observe()
        held = self.finish("--report", self.report(["source/feature.txt", extra]))
        self.assertEqual(held["phase"], "hold")
        self.assertIn("test", held["reason"].lower())

    def test_08_unmapped_native_failure_is_a_disclosed_risk(self):
        self.direct()
        self.observe()
        self.finish(note="passed", reject=True)
        self.finish("--report", self.review_report(standards={}), reject=True)
        result = self.finish("--report", self.review_report(), note="passed")
        self.assertEqual(result["phase"], "decision")
        self.assertEqual(result["result"]["outcome"], "UNTESTED")
        self.assertEqual(result["result"]["claims"]["public"]["native"], "fail")
        self.assertEqual(result["result"]["overall"], "failed")
        self.assertNotIn("repair", result["choices"])
        self.choose("accept", reject=True)
        self.choose("accept", "--risks", "wrong digest", reject=True)
        self.choose("diagnose")
        self.claim("diagnose")
        findings = self.finish(note="reproduced")
        self.assertEqual(findings["result"], result["result"])
        closed = self.choose("accept", "--risks", result["risks"])
        self.assertEqual(closed["phase"], "closed")
        self.assertEqual(closed["result"]["overall"], "failed")
        self.choose("accept", "--risks", result["risks"], reject=True)

    def test_mixed_claims_optional_skip_and_standards(self):
        proposal = self.proposal()
        data = json.loads(proposal.read_text())
        one = data["checks"][0]
        second = self.root / "another.txt"
        second.write_text("candidate")
        data["claims"].append(dict(data["claims"][0], id="another"))
        data["checks"] += [
            dict(one, id="another", claim="another", target="source/another.txt"),
            dict(one, id="style", category="style", required=False),
        ]
        self.direct(proposal=self.write("proposal.json", data))
        self.observe()
        self.finish("--report", self.review_report(skips={"style": "tool missing"}), reject=True)
        self.observe(check="another")
        self.finish("--report", self.review_report(), reject=True)
        state = self.finish(
            "--report",
            self.review_report(
                skips={"style": "tool missing"},
                standards={
                    "summary": "Critique",
                    "violations": ["Unsupported dependency"],
                    "suggestions": ["Shorter name"],
                },
            ),
        )
        self.assertEqual(state["result"]["overall"], "failed")
        self.assertEqual(state["result"]["claims"]["another"]["native"], "pass")
        self.assertEqual(state["result"]["claims"]["public"]["native"], "fail")
        self.assertEqual(state["result"]["skips"]["style"], "tool missing")
        self.assertIn("Unsupported dependency", state["result"]["violations"])
        self.assertNotIn("Shorter name", state["result"]["violations"])

    def test_07_nested_drift_and_12_checkout_drift_during_review(self):
        replace = self.package()
        self.observe()
        replace()
        held = self.finish("--report", self.review_report())
        self.assertEqual(held["phase"], "hold")
        self.assertEqual(held["result"]["outcome"], "INCONCLUSIVE")
        self.assertIn("invalid", held)
        self.direct()
        self.observe()
        (self.root / "unrelated").write_text("x")
        state = self.finish("--report", self.review_report())
        self.assertEqual(state["phase"], "hold")
        self.assertIn("invalid", state)

    def test_09_drift_after_diagnosis_needs_fresh_authorized_qa(self):
        replace = self.package()
        first = self.review()
        self.choose("diagnose")
        self.claim("diagnose")
        diagnosed = self.finish()
        old = dict(self.auth)
        replace()
        held = self.choose("accept", "--risks", diagnosed["risks"])
        self.assertEqual(held["phase"], "hold")
        self.assertTrue(held["invalid"])
        self.assertNotIn("accept", held["choices"])
        self.assertNotIn("repair", held["choices"])
        self.choose("retest", "--reconcile", reject=True)
        replace("candidate")
        self.call(
            "decide",
            self.sid,
            "accept",
            "--note",
            "retry",
            "--risks",
            first["risks"],
            auth=old,
            reject=True,
        )
        self.choose("accept", "--risks", first["risks"], reject=True)
        self.choose("repair", reject=True)
        self.assertTrue(self.call("status", self.sid)["invalid"])
        self.choose("retest", reject=True)
        self.choose("retest", "--reconcile")
        self.claim("review")
        fresh = self.review()
        self.assertNotEqual(fresh["candidate"], first["candidate"])
        self.assertNotIn("invalid", fresh)
        self.choose("accept", "--risks", fresh["risks"])

    def test_changed_unmapped_evidence_stays_invalid_after_restart(self):
        self.direct()
        first = self.review()
        record = self.base / "evidence" / (self.job + ".json")
        data = record.read_bytes()
        record.unlink()
        held = self.choose("accept", "--risks", first["risks"])
        self.assertEqual(held["phase"], "hold")
        record.write_bytes(data)
        self.assertTrue(self.call("status", self.sid)["invalid"])
        self.choose("accept", "--risks", first["risks"], reject=True)
        self.choose("repair", reject=True)
        self.assertEqual(self.choose("stop")["phase"], "closed")

    def test_11_artifact_lineage_blocks_builder_in_fresh_qa(self):
        self.build()
        worker = self.worker
        self.observe(stage="baseline")
        self.source.write_text("candidate")
        self.observe()
        self.finish("--report", self.report(["source/feature.txt"]))
        state = self.start(
            "--kind", "qa", "--proposal", self.proposal(), scope=self.scope(changes=[])
        )
        if state["phase"] == "catchup":
            self.claim("catchup")
            self.finish("--fact", "feature.txt")
        self.reserve("review", worker)
        self.attach("--label", "Completely new", reject=True)
        self.finish("--report", self.review_report(), reject=True)
        self.assertTrue(self.call("recover")["open_worker"])

    def test_owner_implemented_uses_same_boundary(self):
        self.ready()
        owner = self.choose("owner-build")
        self.assertEqual(owner["phase"], "owner-build")
        self.job = owner["submission"]
        self.act("claim", reject=True)
        self.act("submit", "--report", self.report(), reject=True)
        self.observe(stage="baseline")
        self.source.write_text("candidate")
        self.observe()
        state = self.act("submit", "--report", self.report(["source/feature.txt"]))
        self.assertEqual(state["phase"], "review")
        self.claim("review")
        self.assertEqual(self.review()["result"]["claims"]["public"]["native"], "pass")

    def test_04_competing_reservations_across_checkouts(self):
        from concurrent.futures import ThreadPoolExecutor

        other = self.base / "other"
        other.mkdir()
        (other / "feature.txt").write_text("another")
        jobs = [(self.root, self.start()), (other, self.start(root=other))]

        def reserve(pair):
            path, state = pair
            return subprocess.run(
                [self.cli, "--root", path, "claim", state["id"]],
                input=json.dumps(state["auth"]),
                text=True,
                capture_output=True,
                check=False,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(reserve, jobs))
        self.assertEqual(sorted(r.returncode for r in responses), [0, 2])
        states = [self.call("recover", root=folder) for folder, _ in jobs]
        self.assertEqual(sum(r["open_worker"] for r in states), 1)
        self.assertEqual(sum(len(r["pending"]) for r in states), 1)
        self.assertIn("global_busy", states[0])
        self.assertTrue(all(r["global_busy"] for r in states))

    def test_05_reservation_uncertainty_stop_and_rejection(self):
        self.start()
        self.reserve("catchup")
        self.assertEqual(self.call("recover")["state"], "reserved")
        uncertain = self.act("launch", "--state", "uncertain", "--note", "ack lost")
        self.assertEqual(uncertain["state"], "uncertain")
        self.act("cancel", "--note", "timeout", reject=True)
        self.act(
            "reconcile",
            "--assignment",
            "other",
            "--state",
            "stopped",
            "--note",
            "verified",
            reject=True,
        )
        self.attach()
        self.act("launch", "--state", "interrupted", "--note", "wait lost")
        self.finish("--fact", "feature.txt", reject=True)
        self.assertEqual(self.call("recover")["state"], "interrupted")
        done = self.act(
            "reconcile",
            "--assignment",
            self.job,
            "--state",
            "stopped",
            "--note",
            "verified by host",
        )
        self.assertEqual(done["phase"], "hold")
        self.assertFalse(self.call("recover")["open_worker"])
        self.act(
            "reconcile",
            "--assignment",
            self.job,
            "--state",
            "stopped",
            "--note",
            "twice",
            reject=True,
        )
        self.start()
        self.reserve("catchup")
        self.act("launch", "--state", "rejected", "--note", "confirmed launch rejection")
        self.assertFalse(self.call("recover")["open_worker"])
        self.assertEqual(self.call("history", self.sid)[-1]["kind"], "rejected")

    def test_transfer_with_late_worker_and_pending_task(self):
        import shutil

        self.start()
        self.claim("catchup")
        old, task, job = self.auth, self.sid, self.job
        pending = self.start(goal="Separate pending")
        other = self.auth
        self.auth, self.sid = old, task
        clone = self.base / "clone"
        shutil.copytree(self.root, clone)
        self.transfer(root=clone, reject=True)
        successor = self.transfer()
        self.transfer(reject=True)
        self.assertEqual(successor["generation"], old["generation"] + 1)
        self.assertEqual(successor["phase"], "recovery")
        self.finish("--fact", "feature.txt", reject=True)
        self.act("cancel", "--note", "late", reject=True)
        self.call("claim", pending["id"], auth=other, reject=True)
        self.auth = successor["auth"]
        self.act("resume", "--mode", "research", "--note", "too soon", reject=True)
        self.act("reconcile", "--assignment", job, "--state", "partial", "--note", "late result")
        self.assertTrue(self.call("recover")["open_worker"])
        self.act("reconcile", "--assignment", job, "--state", "stopped", "--note", "explicit stop")
        self.act("claim", reject=True)
        self.assertFalse(self.call("recover")["open_worker"])
        self.assertEqual(
            self.call("claim", pending["id"], auth=other)["assignment"]["role"], "catchup"
        )

    def test_race_successors_and_revoke_existing_decisions(self):
        from concurrent.futures import ThreadPoolExecutor

        self.ready()
        old = self.auth

        def compete(_):
            return subprocess.run(
                [
                    self.cli,
                    "--root",
                    self.root,
                    "transfer",
                    self.sid,
                    "--generation",
                    "1",
                    "--via",
                    "chat",
                    "--owner-handoff",
                    "--note",
                    "owner transfer",
                ],
                input="{}",
                text=True,
                capture_output=True,
                check=False,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(compete, range(2)))
        self.assertEqual(sorted(r.returncode for r in responses), [0, 2])
        winner = next(json.loads(r.stdout) for r in responses if r.returncode == 0)
        self.choose("approve", reject=True)
        self.act("cancel", "--note", "old owner", reject=True)
        for result in [
            self.call("status", self.sid),
            self.call("history", self.sid, "--limit", "20"),
            self.call("recover"),
            self.call("handoff", self.sid),
        ]:
            for secret in (old["gate"], old["writer"], old["ticket"], winner["auth"]["writer"]):
                self.assertNotIn(secret, json.dumps(result))
        self.auth = dict(winner["auth"], gate=old["gate"])
        self.choose("approve", reject=True)
        self.act("claim", reject=True)
        fresh = self.act("resume", "--mode", "research", "--note", "explicit new planning")
        self.assertEqual(fresh["round"], 2)
        self.assertEqual(fresh["phase"], "research")

    def test_qa_only_resume_has_no_edit_authority(self):
        self.direct()
        result = self.review()
        view = self.call("handoff", self.sid)
        self.assertEqual(view["candidate"], result["candidate"])
        self.assertEqual(view["claims"]["public"]["native"], "fail")
        self.assertIn("offline", view["constraints"])
        self.assertIn("evidence", view)
        self.auth = self.transfer()["auth"]
        self.act("resume", "--mode", "qa", "--note", "explicit retest only")
        next_job = self.claim("review")
        self.assertNotIn("approval", next_job["inputs"])
        fresh = self.review()
        self.assertNotIn("repair", fresh["choices"])
        self.assertNotIn("approve", fresh["choices"])

    def test_required_outage_optional_recovery_and_false_success(self):
        self.start()
        initial = self.incident("optional", "failed")
        self.assertTrue(initial["notice"])
        self.assertFalse(initial["retry"])
        self.assertFalse(self.incident("optional", "failed")["notice"])
        self.assertTrue(self.incident("optional", "changed", note="new host")["probe"])
        self.assertFalse(self.incident("optional", "changed", note="new host")["probe"])
        self.assertFalse(self.incident("optional", "failed")["notice"])
        self.assertTrue(self.incident("optional", "recovered")["recovered"])
        self.assertTrue(self.incident("optional", "failed")["notice"])
        self.assertTrue(self.incident("read", "failed", op="status")["retry"])
        self.assertFalse(self.incident("read", "failed", op="status")["retry"])
        self.assertFalse(self.incident("verifier", "failed", op="verify", note="success!")["retry"])
        held = self.call("status", self.sid)
        self.assertIn("optional", held["health"])
        self.assertIn("verify", held["health"]["blocking"])
        self.act("claim", reject=True)
        self.incident("verifier", "recovered", op="verify", note="required verifier restored")
        self.claim("catchup")
        self.finish("--fact", "feature.txt")
        self.assertTrue(self.incident("product", "failed", op="test")["halt"])
        self.assertIn("test", self.call("status", self.sid)["health"]["product"])
        self.act("claim", reject=True)

    def test_read_only_legacy_rollback_and_unresolved_slot(self):
        import hashlib
        import sqlite3

        path = self.base / "frostbolt/projects.sqlite3"
        st = self.root.stat()
        key = hashlib.sha256(
            str(self.root).encode() + b"\0" + f"{st.st_dev}:{st.st_ino}".encode()
        ).hexdigest()
        db = sqlite3.connect(path)
        db.executescript("""
            CREATE TABLE tasks(id TEXT PRIMARY KEY,k TEXT,busy INTEGER,doc TEXT);
            CREATE TABLE events(id TEXT,stamp TEXT,kind TEXT,data TEXT);
            CREATE TABLE projects(k TEXT PRIMARY KEY,flag TEXT,brief TEXT,stamp TEXT);
        """)
        doc = {"id": "old", "phase": "build", "job": {"ticket": "secret"}, "gate": "hidden"}
        db.execute("INSERT INTO tasks VALUES ('old',?,1,?)", (key, json.dumps(doc)))
        db.execute("INSERT INTO events VALUES ('old','then','claim',?)", (json.dumps(doc),))
        db.commit()
        before = path.read_bytes()
        self.assertTrue(self.call("recover")["legacy_busy"])
        self.assertIn("0.5", self.call("status", "old")["version"])
        self.assertNotIn("secret", json.dumps(self.call("history", "old")))
        self.call(
            "begin", "--via", "chat", "--goal", "blocked", "--scope", self.scope(), reject=True
        )
        self.assertFalse((path.parent / "supervised-v6.sqlite3").exists())
        self.assertEqual(path.read_bytes(), before)
        db.execute("UPDATE tasks SET busy=0")
        db.commit()
        db.close()
        frozen = path.read_bytes()
        self.start()
        self.assertTrue((path.parent / "supervised-v6.sqlite3").exists())
        self.call("claim", "old", auth=self.auth, reject=True)
        self.call("decide", "old", "hidden", "approve", "--note", "replay", reject=True)
        self.assertEqual(self.call("history", "old")[0]["kind"], "claim")
        self.assertEqual(path.read_bytes(), frozen)

    def test_external_import_failure_is_not_red(self):
        self.source.write_text("import absent_runtime_3294")
        self.build(proposal=self.external_proposal())
        record = self.external("baseline")
        error = self.observe("--record", record, stage="baseline")
        self.assertEqual(error["result"], "error")
        self.source.write_text("print('candidate', end='')")
        self.observe("--record", self.external("candidate"))
        self.finish("--report", self.report(["source/feature.txt"]), reject=True)

    def test_external_measurements_need_actual_capture_and_reproduction(self):
        self.source.write_text("print('other', end='')")
        self.build(proposal=self.external_proposal())
        first = self.external("baseline")
        self.assertEqual(self.observe("--record", first, stage="baseline")["result"], "fail")
        self.source.write_text("print('candidate', end='')")
        green = self.external("candidate")
        self.assertEqual(self.observe("--record", green)["result"], "pass")
        self.finish("--report", self.report(["source/feature.txt"]))
        self.claim("review")
        self.observe("--record", green, reject=True)
        second = self.external("candidate")
        self.assertEqual(self.observe("--record", second)["result"], "pass")
        state = self.finish("--report", self.review_report())
        self.assertEqual(state["result"]["claims"]["public"]["native"], "pass")
        (second.parent / "out").write_text("replacement")
        self.assertEqual(self.choose("accept", "--risks", state["risks"])["phase"], "hold")

    def test_sticky_unreadable_before_observation(self):
        self.package()
        folder = self.base / "package"
        away = self.base / "detached"
        folder.rename(away)
        self.observe(reject=True)
        folder_path = away.rename(folder)
        self.assertEqual(folder_path, folder)
        self.assertIn("invalid", self.call("status", self.sid))
        self.assertTrue(self.call("recover")["open_worker"])
        self.observe(reject=True)
        held = self.finish("--report", self.review_report())
        self.assertEqual(held["phase"], "hold")
        self.assertNotIn("accept", held["choices"])

    def test_reused_worker_requires_stop_before_new_attachment(self):
        self.start()
        self.claim("catchup", worker="same")
        self.finish("--fact", "feature.txt")
        self.reserve("research", worker="same")
        self.attach(reject=True)
        self.worker = "replacement"
        self.attach(reject=True)
        self.assertTrue(self.call("recover")["open_worker"])
        self.act(
            "reconcile",
            "--assignment",
            self.job,
            "--state",
            "stopped",
            "--note",
            "confirmed stopped",
        )

    def test_mapped_claim_cannot_omit_receipt(self):
        self.direct(proposal=self.proposal(feature="mapped"))
        self.observe()
        self.finish("--report", self.review_report(), reject=True)

    def test_pending_claim_and_partial_evidence_index(self):
        self.direct()
        first = self.call("handoff", self.sid)
        self.assertEqual(first["claims"]["public"]["native"], "pending")
        recorded = self.observe()
        index = self.call("evidence", self.sid)
        self.assertEqual(index["observations"][0]["invocation"], recorded["invocation"])
        self.assertEqual(index["observations"][0]["result"], "fail")
        self.assertNotIn(self.auth["ticket"], json.dumps(index))
        self.assertNotIn(self.auth["writer"], json.dumps(index))

    def test_lint_preexisting_and_new_package_scope_gap(self):
        package = self.base / "created-during-build"
        fixed = self.root / "lint"
        fixed.write_text("preexisting")
        template = self.proposal()
        doc = json.loads(template.read_text())
        doc["checks"].append(
            dict(doc["checks"][0], id="lint", target="source/lint", category="lint")
        )
        changes = ["source/feature.txt", "package"]
        self.build(
            proposal=self.write(template, doc),
            scope=self.scope(package=str(package), changes=changes),
        )
        self.observe(stage="baseline")
        self.observe(check="lint", stage="baseline")
        self.source.write_text("candidate")
        package.write_text("untested")
        self.observe()
        self.observe(check="lint")
        result = self.finish("--report", self.report(changes))
        self.assertEqual(result["build"]["preexisting"], ["lint"])
        self.claim("review")
        self.observe(check="lint")
        reviewed = self.review()
        self.assertEqual(reviewed["result"]["overall"], "failed")
        self.assertEqual(reviewed["result"]["package"], "unverified")

    def test_role_brief_links_pin_the_active_proposal(self):
        path = self.proposal()
        self.start()
        catchup = self.claim("catchup")
        self.assertNotIn("proposal", catchup["inputs"])
        self.finish("--fact", "feature.txt")
        self.claim("research")
        self.finish("--proposal", path)
        design = self.claim("design")
        self.assertEqual(design["inputs"]["proposal"]["path"], str(path))
        self.assertNotIn("checks", design["inputs"]["proposal"])
        self.finish("--counterexample", "Decoy")
        spec = json.loads(path.read_text())
        spec["claims"][0]["negative"] = "different"
        self.write(path, spec)
        self.assertEqual(self.choose("approve")["phase"], "hold")

    def test_03_repeated_decision_and_completed_job_recovery(self):
        self.ready()
        approval = dict(self.auth)
        result = self.choose("approve")
        self.assertEqual(result["phase"], "build")
        self.call("decide", self.sid, "approve", "--note", "again", auth=approval, reject=True)
        self.assertEqual(self.call("status", self.sid)["phase"], "build")
        recovery = self.call("recover")
        self.assertFalse(recovery["open_worker"])
        self.assertEqual(recovery["pending"][0]["last_assignment"]["outcome"], "completed")
        self.assertEqual(recovery["pending"][0]["last_assignment"]["id"], self.job)

    def test_new_test_may_precede_first_red_and_no_other_changes(self):
        approved = self.base / "test-script"
        approved.write_text("compare against an independent result")
        new_test = "source/test_new.py"
        self.build(
            proposal=self.proposal(new_tests={new_test: str(approved)}),
            scope=self.scope(changes=["source/feature.txt", new_test]),
        )
        (self.root / "test_new.py").write_bytes(approved.read_bytes())
        self.assertEqual(self.observe(stage="baseline")["result"], "fail")
        self.source.write_text("candidate")
        self.observe()
        result = self.finish("--report", self.report(["source/feature.txt", new_test]))
        self.assertEqual(result["phase"], "review")
        self.assertIn(new_test, result["build"]["verification_paths"])

    def test_scope_changes_start_fresh_design_and_owner_build_is_private(self):
        self.ready()
        self.choose("approve")
        new = self.transfer()
        self.auth = new["auth"]
        self.act("resume", "--mode", "qa", "--note", "no candidate", reject=True)
        self.act("resume", "--mode", "research", "--note", "owner requested fresh plan")
        brief = self.claim("research")
        self.assertNotIn("approval", brief["inputs"])
        self.finish("--proposal", self.proposal())
        self.claim("design")
        self.finish("--counterexample", "bad value")
        self.choose("owner-build")
        self.act("claim", reject=True)
        self.act("cancel", "--note", "stop")
        self.assertEqual(self.call("status", self.sid)["phase"], "closed")

    def test_ambiguous_revision_immediately_withdraws_prior_approval(self):
        self.ready()
        old = dict(self.auth)
        path = self.write("conflict", {"goal": "Revisit", "replace": {"package": str(self.root)}})
        hold = self.choose("revise", "--revision", path)
        self.assertEqual(hold["phase"], "hold")
        self.call("decide", self.sid, "approve", "--note", "superseded", auth=old, reject=True)
        self.assertNotIn("approve", hold["choices"])
        self.choose(
            "revise", "--revision", self.write("reconciled", {"goal": "Revisit", "replace": {}})
        )
        self.assertEqual(self.claim("research")["inputs"]["goal"], "Revisit")

    def test_diagnosis_only_transfer_never_reissues_old_qa_decision(self):
        self.direct()
        risk = self.review()["risks"]
        self.auth = self.transfer()["auth"]
        self.act("resume", "--mode", "diagnose", "--note", "Diagnosis only")
        self.claim("diagnose")
        findings = self.finish()
        self.assertNotIn("accept", findings["choices"])
        self.choose("accept", "--risks", risk, reject=True)
        self.choose("repair", reject=True)

    def test_legacy_argv_error_does_not_echo_credentials(self):
        error = self.call(
            "decide", "task", "legacy-ticket-value", "accept", "--note", "old", reject=True
        )
        self.assertNotIn("legacy-ticket-value", json.dumps(error))
        error = self.call(
            "finish",
            "task",
            "legacy-ticket-value",
            "--worker",
            "old",
            "--note",
            "test",
            reject=True,
        )
        self.assertNotIn("legacy-ticket-value", json.dumps(error))
        self.assertIn("0.6", error["reason"])

    def test_independent_expectation_cannot_be_the_subject(self):
        path = self.proposal()
        body = json.loads(path.read_text())
        body["claims"][0]["expectation"] = str(self.source)
        self.call(
            "begin",
            "--via",
            "chat",
            "--kind",
            "qa",
            "--goal",
            "public behavior",
            "--scope",
            self.scope(changes=[]),
            "--proposal",
            self.write(path, body),
            reject=True,
        )

    def test_deliberate_scratch_and_package_coverage_bounds(self):
        self.package()
        (self.base / "evidence" / "progress").write_text("allowed log")
        result = self.review()
        self.assertEqual(result["result"]["package"], "content-only")
        self.assertEqual(result["result"]["overall"], "open")
        self.assertNotIn("repair", result["choices"])

    def test_new_external_package_does_not_follow_replaced_parent(self):
        parent = self.base / "destination"
        parent.mkdir()
        self.ready(scope=self.scope(package=str(parent / "new")))
        parent.rename(self.base / "previous")
        parent.mkdir()
        self.assertEqual(self.choose("approve")["phase"], "hold")

    def test_helper_procedure_and_runtime_are_frozen_for_design(self):
        self.ready()
        checker = self.cli.parents[1] / "lib" / "observations.py"
        checker.write_text(checker.read_text() + "\n# changed after design\n")
        held = self.choose("approve")
        self.assertEqual(held["phase"], "hold")
        self.assertNotIn("approve", held["choices"])
        self.act("claim", reject=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
