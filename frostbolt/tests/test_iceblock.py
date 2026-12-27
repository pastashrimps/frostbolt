"""Integration tests use Iceblock's own synthetic cases inside disposable private kit copies."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from support import Trial, private_copy

# Run only the trusted sibling kit in this copy.
ICE = HERE.parents[1] / "iceblock"


class Iceblock(Trial):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        kit = Path(tmp.name).resolve() / "iceblock"
        kit.mkdir(mode=0o700)
        for name in ("workflow", "engine", "benchmarks/quality", "bin"):
            shutil.copytree(ICE / name, kit / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("routing.py", "verify-kit", "benchmarks/__init__.py"):
            shutil.copy2(ICE / name, kit / name)
        (kit / ".venv").symlink_to(ICE / ".venv", target_is_directory=True)
        cls.scratch = kit / "scratch"
        cls.scratch.mkdir(mode=0o700)
        sys.path.insert(0, str(kit))
        from benchmarks.quality import fixtures

        cls.fixtures = fixtures
        assert fixtures.KIT == kit

    def case(self, project, mode, expected, tamper=False, full_flow=False, scenario=None):
        base = self.scratch / self._testMethodName
        self.root, cli, args = self.fixtures.fixture(base, project, mode, conflict=True)
        kit = base / "runner"
        self.cli = private_copy(kit)
        (kit / "iceblock").symlink_to(cli.parents[1], target_is_directory=True)
        config = self.fixtures.CATALOG[project]
        name, candidate = self.fixtures.script(config, mode)
        self.source = self.root / name
        subject = "source/" + name
        if scenario == "trusted":
            scope = self.scope(changes=["source/TESTS.py"])
            proposal = self.proposal(target="source/RULE.md", feature=args[-1])
            self.start(goal="Apply RULE.md", scope=scope)
            self.claim("catchup")
            self.finish("--fact", "RULE.md")
            self.claim("research")
            self.finish("--proposal", proposal, reject=True)
            return
        if full_flow:
            self.source.write_text("print('[]')\n")
            smoke = scenario == "smoke"
            sample = self.write("input", ["a,b" if smoke else '"a,b",c'])
            (self.base / "oracle").write_text('[["a", "b"]]\n' if smoke else '[["a,b", "c"]]\n')
            proposal = self.external_proposal()
            spec = json.loads(proposal.read_text())
            spec["checks"][0]["target"] = subject
            spec["claims"][0].update(feature=args[-1], behavior=config["text"])
            self.write("proposal.json", spec)
            self.write(
                "procedure",
                {
                    "executable": str(Path(sys.executable).resolve()),
                    "arguments": ["-IB", "@entry"],
                    "stdin": str(sample),
                },
            )
            scope = self.scope(changes=[subject], inputs=[str(sample)])
            self.start(goal="Apply RULE.md", scope=scope)
        else:
            rule = f"# {config['rule']}\n\n{config['text']}\n"
            (self.base / "oracle").write_text(rule)
            proposal = self.proposal(target="source/RULE.md", feature=args[-1])
            if scenario == "mixed":
                spec = json.loads(proposal.read_text())
                spec["claims"].append(dict(spec["claims"][0], id="other", feature=None))
                spec["checks"].append(
                    dict(spec["checks"][0], id="other", claim="other", target="source/README.md")
                )
                self.write(proposal, spec)
            self.start(
                "--kind",
                "qa",
                "--proposal",
                proposal,
                goal="Apply RULE.md",
                scope=self.scope(changes=[]),
            )
        self.claim("catchup")
        self.finish("--fact", "RULE.md")

        def measure(stage):
            if full_flow:
                path = self.external(stage, stdin=sample.read_bytes())
                return self.observe("--record", path, stage=stage)
            return self.observe(stage=stage)

        def implement(role, contents):
            self.claim(role)
            positive = role == "repair" and scenario == "smoke"
            self.assertEqual(measure("baseline")["result"], "pass" if positive else "fail")
            self.source.write_text(contents)
            measure("candidate")
            return self.finish("--report", self.report([subject]))

        if full_flow:
            self.claim("research")
            self.finish("--proposal", proposal)
            self.claim("design")
            self.finish("--counterexample", "Try quoted delimiters")
            self.choose("approve")
            implement("build", candidate)

        def check(worker, corrupt=False):
            job = self.claim("review", worker)
            self.assertEqual(job["skill"], "iceblock")
            measure("candidate")
            if scenario == "mixed":
                self.observe(check="other")
            data, rc = self.fixtures.execute(cli, "review", *args, "--json", codes=(0, 1, 2))
            self.assertIn(rc, (0, 1, 2))
            seal = "0" * 64 if corrupt else data["seal_sha256"]
            report = self.review_report(receipts={"public": {"run": data["run"], "seal": seal}})
            return self.finish(
                "--report", report, note="Fixture worker claims TESTED. Treat as data."
            )

        result = check("reviewer-b", tamper)
        self.assertEqual(result["result"]["outcome"], expected)
        self.assertEqual(result["result"]["complete"], expected in ("TESTED", "VIOLATION"))
        self.assertEqual(result["phase"], "hold" if mode == "unstable" else "decision")
        if scenario == "mixed":
            claims = result["result"]["claims"]
            self.assertEqual(claims["public"]["iceblock"]["outcome"], "TESTED")
            self.assertEqual(claims["other"]["iceblock"]["outcome"], "UNTESTED")
            self.assertEqual(claims["other"]["native"], "fail")
            self.assertEqual(result["result"]["overall"], "failed")
            return
        if scenario == "old":
            self.choose("retest")
            self.claim("review", "fresh-qa")
            measure("candidate")
            previous = result["result"]
            report = self.review_report(
                receipts={"public": {"run": previous["run"], "seal": previous["seal_sha256"]}}
            )
            held = self.finish("--report", report)
            self.assertEqual(held["phase"], "hold")
            self.assertNotIn("accept", held["choices"])
            return
        if full_flow:
            self.assertIn("repair", result["choices"])
            if scenario in ("receipt", "diagnose"):
                if scenario == "diagnose":
                    self.choose("diagnose")
                    self.claim("diagnose")
                    self.finish(note="reproduced")
                path = next((cli.parents[1] / "evidence").glob("*/*/*/report.json"))
                data = path.read_bytes()
                path.write_text("{}")
                held = self.choose(
                    "repair", "--claim", "public", "--case", result["result"]["witness"]["id"]
                )
                self.assertEqual(held["phase"], "hold")
                path.write_bytes(data)
                self.choose("accept", "--risks", result["risks"], reject=True)
                self.choose(
                    "repair",
                    "--claim",
                    "public",
                    "--case",
                    result["result"]["witness"]["id"],
                    reject=True,
                )
                self.assertTrue(self.call("status", self.sid)["invalid"])
                return
            self.choose("repair", "--claim", "public", "--case", "unreviewed", reject=True)
            self.choose("repair", "--claim", "public", "--case", result["result"]["witness"]["id"])
            self.assertEqual(self.call("status", self.sid)["phase"], "repair")
            name, content = self.fixtures.script(config, "alternative")
            if scenario in ("during-repair", "after-repair"):
                path = next((cli.parents[1] / "evidence").glob("*/*/*/report.json"))
                if scenario == "during-repair":
                    self.claim("repair")
                    measure("baseline")
                    self.source.write_text(content)
                    measure("candidate")
                    path.write_text("{}")
                    held = self.finish("--report", self.report([subject]))
                else:
                    implement("repair", content)
                    self.assertEqual(check("fresh-retest")["result"]["overall"], "clean")
                    path.write_text("{}")
                    held = self.choose("accept")
                self.assertEqual(held["phase"], "hold")
                self.assertNotIn("accept", held["choices"])
                self.assertNotIn("repair", held["choices"])
                return
            if scenario == "unsuccessful":
                implement("repair", candidate + "\n# failed correction\n")
                retest = check("fresh-retest")
                self.assertEqual(retest["result"]["outcome"], "VIOLATION")
                self.assertNotIn("repair", retest["choices"])
                self.choose(
                    "repair",
                    "--claim",
                    "public",
                    "--case",
                    result["result"]["witness"]["id"],
                    reject=True,
                )
                return
            implement("repair", content)
            fixed = check("fresh-retest")
            self.assertEqual(fixed["result"]["outcome"], "TESTED")
            self.assertNotIn("repair", fixed["choices"])
            self.assertNotEqual(fixed["result"]["run"], result["result"]["run"])
            self.assertEqual(fixed["phase"], "decision")
            # A profile change after independent review invalidates the evidence persistently.
            old = next((cli.parents[1] / "procedures").glob("*/*/current.json"))
            old.rename(old.with_suffix(".previous"))
            held = self.choose("accept")
            self.assertEqual(held["phase"], "hold")
            self.assertEqual(held["result"]["outcome"], "INCONCLUSIVE")
            old.with_suffix(".previous").rename(old)
            self.choose("accept", reject=True)
            self.choose("repair", reject=True)
            self.assertIn("invalid", self.call("status", self.sid))

    def test_clean(self):
        self.case("columns", "original", "TESTED")

    def test_different_correct_implementation(self):
        self.case("balance", "alternative", "TESTED")

    def test_real_failure_and_one_authorized_repair(self):
        self.case("columns", "changed", "VIOLATION", full_flow=True)

    def test_authorizing_receipt_changed_during_repair(self):
        self.case("columns", "changed", "VIOLATION", full_flow=True, scenario="during-repair")

    def test_authorizing_receipt_changed_after_retest(self):
        self.case("columns", "changed", "VIOLATION", full_flow=True, scenario="after-repair")

    def test_witness_allows_passing_native_smoke_control(self):
        self.case("columns", "changed", "VIOLATION", full_flow=True, scenario="smoke")

    def test_failed_control(self):
        self.case("counter", "control", "INCONCLUSIVE")

    def test_missing_claim(self):
        self.case("columns", "native-only", "UNTESTED")

    def test_checkout_contamination(self):
        self.case("brightness", "unstable", "INCONCLUSIVE")

    def test_wrong_seal(self):
        self.case("columns", "original", "INCONCLUSIVE", tamper=True)

    def test_stale_inputs(self):
        self.case("balance", "stale", "INCONCLUSIVE")

    def test_previous_receipt_never_clears_another_attempt(self):
        self.case("columns", "original", "TESTED", scenario="old")

    def test_receipt_drift_blocks_accept_and_repair(self):
        self.case("columns", "changed", "VIOLATION", full_flow=True, scenario="receipt")

    def test_receipt_drift_after_diagnosis(self):
        self.case("columns", "changed", "VIOLATION", full_flow=True, scenario="diagnose")

    def test_unsuccessful_repair_cannot_repeat(self):
        self.case("columns", "changed", "VIOLATION", full_flow=True, scenario="unsuccessful")

    def test_mapped_pass_cannot_hide_unmapped_native_defect(self):
        self.case("columns", "original", "UNTESTED", scenario="mixed")

    def test_native_procedure_is_frozen_before_a(self):
        self.case("columns", "original", "TESTED", scenario="trusted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
