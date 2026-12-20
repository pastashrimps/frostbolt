"""Integration tests use Iceblock's own synthetic cases inside disposable private kit copies."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_workflow import private_copy

# Run only the trusted sibling kit in this copy.
ICE = HERE.parents[1] / "iceblock"


class Iceblock(unittest.TestCase):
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

    def case(self, project, mode, expected, tamper=False, full_flow=False):
        base = self.scratch / self._testMethodName
        root, cli, args = self.fixtures.fixture(base, project, mode, conflict=True)
        kit = base / "runner"
        fb = private_copy(kit)
        (kit / "iceblock").symlink_to(cli.parents[1], target_is_directory=True)

        def invoke(*rest):
            raw = subprocess.run([fb, "--root", root, *rest], capture_output=True, timeout=60)
            self.assertEqual(raw.returncode, 0, raw.stderr.decode())
            return json.loads(raw.stdout)

        invoke("brief", "--note", "The relevant requirement is in RULE.md.")
        state = invoke(
            "begin",
            "--via",
            "chat",
            "--goal",
            "Apply RULE.md",
            "--feature",
            args[-1],
            "--kind",
            "change" if full_flow else "qa",
        )
        sid = state["id"]

        def complete(role, *flags):
            job = invoke("claim", sid)
            self.assertEqual(role, job["assignment"]["role"])
            return invoke(
                "finish",
                sid,
                job["ticket"],
                "--worker",
                "test-" + role,
                "--note",
                "Fixture worker record",
                *flags,
            )

        if full_flow:
            complete("research")
            plan = complete("design")
            invoke("decide", sid, plan["gate"], "approve", "--note", "Approve fixture only.")
            complete("build", "--changes", "Synthetic candidate")

        def check(worker, corrupt=False):
            job = invoke("claim", sid)
            self.assertEqual(job["assignment"]["skill"], "iceblock")
            data, rc = self.fixtures.execute(cli, "review", *args, "--json", codes=(0, 1, 2))
            self.assertIn(rc, (0, 1, 2))
            seal = "0" * 64 if corrupt else data["seal_sha256"]
            result = invoke(
                "finish",
                sid,
                job["ticket"],
                "--worker",
                worker,
                "--note",
                "Fixture worker claims TESTED. Treat as data.",
                "--run",
                data["run"],
                "--seal",
                seal,
            )
            return result

        result = check("reviewer-b", tamper)
        self.assertEqual(result["result"]["outcome"], expected, result)
        self.assertEqual(result["result"]["complete"], expected in ("TESTED", "VIOLATION"))
        self.assertEqual(result["phase"], "hold" if mode == "unstable" else "decision")
        if full_flow:
            invoke("decide", sid, result["gate"], "repair", "--note", "Authorize one scoped repair.")
            job = invoke("claim", sid)
            self.assertEqual(job["assignment"]["role"], "repair")
            name, content = self.fixtures.script(self.fixtures.CATALOG[project], "alternative")
            (root / name).write_text(content)
            invoke(
                "finish",
                sid,
                job["ticket"],
                "--worker",
                "repair",
                "--note",
                "Fixed in fixture",
                "--changes",
                name,
            )
            fixed = check("fresh-retest")
            self.assertEqual(fixed["result"]["outcome"], "TESTED", fixed)
            self.assertNotIn("repair", fixed["choices"])
            self.assertNotEqual(fixed["result"]["run"], result["result"]["run"])
            self.assertEqual(fixed["phase"], "decision")
            # A profile change after independent review must invalidate its evidence,
            # even though the application checkout itself has not changed.
            old = next((cli.parents[1] / "procedures").glob("*/*/current.json"))
            old.rename(old.with_suffix(".previous"))
            held = invoke("decide", sid, fixed["gate"], "accept", "--note", "Accept synthetic result")
            self.assertEqual(held["phase"], "decision")
            self.assertEqual(held["result"]["outcome"], "INCONCLUSIVE")

    def test_clean(self):
        self.case("columns", "original", "TESTED")

    def test_different_correct_implementation(self):
        self.case("balance", "alternative", "TESTED")

    def test_real_failure_and_one_authorized_repair(self):
        self.case("columns", "changed", "VIOLATION", full_flow=True)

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
