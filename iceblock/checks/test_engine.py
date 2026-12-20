"""Negative controls for trust, identity, calibration and isolation. No user project required."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from engine.evidence import Claim, Gap, compare, parse, same, exit_code
from engine.gate import calibrate, check
from engine.history import timeline
from engine.registry import KIT, approved, key, inspect, pin, profile, record, write
from engine import registry
from engine.drivers import invoke, run_process
from routing import select


def sample():
    return dict(
        format="riptide-claim/1",
        feature="expiry",
        behavior="Read cache with a fixed clock.",
        version=1,
        requirement=dict(
            id="Q84",
            text="Only hit before creation plus lifetime.",
            authority="Contract Q84",
            references=["policy.txt"],
        ),
        domain=dict(input="integer", output="integer", limits="Created at 100. Lifetime 5."),
        examples=[dict(id="before", input=104, expected=1), dict(id="exact", input=105, expected=0)],
        sources=["implementation.txt"],
        exclusions=["Other clocks"],
        standards=[],
        faults=dict(exact=1),
    )


class Claims(unittest.TestCase):
    def test_new_comparator_never_accepts_forecasts(self):
        c = Claim(sample())
        a, b = dict(before=1, exact=0), dict(before=1, exact=1)
        self.assertEqual(compare(c, a, a)["outcome"], "TESTED")
        self.assertEqual(compare(c, b, b)["outcome"], "VIOLATION")
        self.assertEqual(compare(c, b, b)["witnesses"][0]["input"], 105)
        self.assertEqual(compare(c, {}, {}, selected=[])["outcome"], "UNTESTED")
        with self.assertRaises(TypeError):
            compare(c, b, b, forecast=1)
        with self.assertRaises(Gap):
            compare(c, b, a)

    def test_type_equality_recursive(self):
        self.assertFalse(same([{"nested": 1}], [{"nested": True}]))
        self.assertFalse(same(1.0, 1))
        self.assertTrue(same(dict(b=2, a=1), dict(a=1, b=2)))
        c = Claim(sample())
        for value in (True, 0.0, {}, None, [], "0"):
            case = dict(before=1, exact=value)
            with self.assertRaises(Gap):
                compare(c, case, case)

    def test_strict_json(self):
        for value in (
            '{"k":1,"k":2}',
            '{"o":{"x":0,"x":1}}',
            "NaN",
            "1e800",
            '"\\ud800"',
            '{"a":Infinity}',
            "no",
        ):
            with self.assertRaises(Gap):
                parse(value)

    def test_bad_domains_and_self_reference(self):
        data = sample()
        for alteration in (
            dict(examples=[]),
            dict(examples=data["examples"] * 2),
            dict(behavior=""),
            dict(standards=[{"name": "out of scope"}]),
            dict(version=True),
            dict(sources=["policy.txt"]),
            dict(faults={}),
            dict(faults=dict(exact=0)),
            dict(faults=dict(exact=True)),
            dict(faults=dict(missing=1)),
            dict(feature="../x"),
        ):
            with self.assertRaises(Gap):
                Claim(dict(data, **alteration))
        data["examples"][0]["input"] = 104.0
        with self.assertRaises(Gap):
            Claim(data)

    def test_coverage_or_wrong_run(self):
        c = Claim(sample())
        first = {"id": "before", "value": 1}
        second = {"id": "exact", "value": 0}
        for bad in (
            [],
            [first],
            [first, first],
            [second, first],
            [first, second, second],
            [first, dict(second, expected=0)],
            [first, dict(second, value=False)],
        ):
            with self.assertRaises(Gap):
                c.observations({"run": "a", "observations": bad}, "a")
        for bad in (
            dict(run="stale", observations=[first, second]),
            dict(run="a", observations=[first, second], outcome="TESTED"),
        ):
            with self.assertRaises(Gap):
                c.observations(bad, "a")

    def test_same_failure_or_different_fault_blocks_calibration(self):
        c = Claim(sample())
        a, b, d = dict(before=1, exact=0), dict(before=1, exact=1), dict(before=0, exact=0)
        good, bad, wrong = compare(c, a, a), compare(c, b, b), compare(c, d, d)
        for left, right in ((good, good), (bad, bad), (good, wrong), (bad, good)):
            with self.assertRaises(Gap):
                calibrate(c, left, right)
        self.assertEqual(calibrate(c, good, bad)["outcome"], "TESTED")

    def test_status_codes(self):
        self.assertEqual(
            [exit_code(s) for s in ("TESTED", "VERIFIED", "VIOLATION", "INCONCLUSIVE", "UNTESTED")],
            [0, 0, 1, 2, 2],
        )


PROGRAM = """import json,os,sys
from pathlib import Path
root,specimen=Path(sys.argv[1]),sys.argv[2]
request=json.load(sys.stdin)
if set(request)!={"run","probes"} or any(set(x)!={"id","input"} for x in request['probes']):
    raise ValueError("Driver received more than inputs.")
if 'CANARY_BENCH' in os.environ or Path.home()!=Path.cwd() or Path(os.environ["TMPDIR"])!=Path.cwd():
    raise ValueError("Child environment was inherited.")
Path("seen").touch(exist_ok=False)
mode=(root/'implementation.txt').read_text() if specimen=="live" else specimen
results=[]
for r in request["probes"]:
    x=r["input"]
    if mode=="wrong":
        y=int(x<=105)
    elif mode=="bad":
        y=True
    else:y=int(x<105)
    results.append(dict(id=r["id"],value=y))
if mode=="stale":request["run"]="stale"
if mode=="malformed":print('garbage')
if mode=="crash":raise RuntimeError("child failure")
if mode=="drift":(root/'implementation.txt').write_text("new")
if mode=="poison":(root/'policy.txt').write_text("new")
print(json.dumps(dict(run=request["run"],observations=results)))
"""


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=KIT / "scratch")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.kit = self.base / "kit"
        self.kit.mkdir()
        for name in ("engine", "examples"):
            shutil.copytree(KIT / name, self.kit / name)
        for name in ("verify-kit", "routing.py"):
            shutil.copy2(KIT / name, self.kit / name)
        (self.kit / ".venv").symlink_to((KIT / ".venv").resolve(), target_is_directory=True)
        self.root = self.base / "project"
        self.folder = self.fixture(self.root, "A-rule")

    def fixture(self, root, guide):
        root.mkdir()
        (root / "policy.txt").write_text("Q84 exclusive expiry.")
        (root / "implementation.txt").write_text("correct")
        folder = profile(root, "expiry", self.kit, create=True)
        (folder / "assets").mkdir()
        (folder / "assets" / "reader.py").write_text(PROGRAM)
        driver = dict(
            kind="python",
            entry="assets/reader.py",
            specimens=dict(good="new", faulty="wrong", subject="live"),
            policy="tracked",
            support=[],
            timeout=4,
        )
        write(folder / "claim.json", sample())
        write(folder / "driver.json", driver)
        write(folder / "guide.md", guide.encode())
        actual = inspect(root, "expiry", self.kit)["fingerprint"]
        pin(root, "expiry", actual, "test-fixture", self.kit)
        return folder

    def run_gate(self, mode="correct", **kwargs):
        (self.root / "implementation.txt").write_text(mode)
        return check(self.root, "expiry", self.kit, **kwargs)

    def test_real_cli_draft_and_explicit_review(self):
        new = self.base / "blank"
        new.mkdir()

        def cli(op, *extra, rc=0):
            r = subprocess.run(
                [self.kit / "verify-kit", op, new, "--feature", "expiry", *extra],
                text=True,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(r.returncode, rc, (r.stdout, r.stderr))
            return json.loads(r.stdout)

        draft = cli("draft")
        self.assertFalse(list(new.iterdir()))
        self.assertTrue(Path(draft["directory"]).is_relative_to(self.kit))
        cli("draft", rc=2)
        cli("inspect", rc=2)
        cli("check", "--json", rc=2)
        (new / "implementation.txt").write_text("correct")
        (new / "policy.txt").write_text("Q84")
        path = Path(draft["directory"])
        shutil.copytree(self.folder, path, dirs_exist_ok=True)
        sig = cli("inspect")["fingerprint"]
        cli("pin", "--fingerprint", "bogus", "--reviewer", "review", rc=2)
        cli("pin", "--fingerprint", sig, "--reviewer", "review")
        self.assertEqual(cli("check", "--json")["outcome"], "TESTED")
        (new / "implementation.txt").write_text("wrong")
        self.assertEqual(cli("check", "--json", rc=1)["outcome"], "VIOLATION")
        self.assertEqual(len(cli("history")["runs"]), 3)

    def test_root_a_b_a_and_untrusted_checkout_guide(self):
        b = self.base / "another"
        folder_b = self.fixture(b, "B-rule")
        rogue = self.root / ".iceblock"
        rogue.mkdir()
        (rogue / "index.json").write_text('{"expiry":"untrusted"}')
        (rogue / "expiry.md").write_text("borrow this")
        unrelated = self.base / "other"
        unrelated.mkdir()
        with patch.object(registry, "read", wraps=registry.read) as calls:
            self.assertEqual(select(self.root, kit=self.kit)["route"], "index")
            self.assertEqual(select(self.root, "other", self.kit)["route"], "native")
            self.assertFalse(any(c.args[1] == "guide.md" for c in calls.call_args_list))
            for r, answer in ((self.root, "A-rule"), (b, "B-rule"), (self.root, "A-rule")):
                self.assertEqual(select(r, "expiry", self.kit)["guide"], answer)
            self.assertEqual(
                [c.args[0] for c in calls.call_args_list if c.args[1] == "guide.md"],
                [self.folder, folder_b, self.folder],
            )
        self.assertEqual(select(unrelated, "expiry", self.kit)["route"], "native")
        self.assertEqual(check(unrelated, "expiry", self.kit, save=False)["outcome"], "INCONCLUSIVE")

    def test_pin_stale_approval_and_explicit_replacement(self):
        old = record(self.root, "expiry", self.kit)[0]
        before = inspect(self.root, "expiry", self.kit)
        (self.folder / "guide.md").write_text("Edited")
        with self.assertRaises(Gap):
            pin(self.root, "expiry", before["fingerprint"], "qa", self.kit)
        with self.assertRaises(Gap):
            select(self.root, "expiry", self.kit)
        with self.assertRaises(Gap):
            pin(
                self.root,
                "expiry",
                inspect(self.root, "expiry", self.kit)["fingerprint"],
                "qa",
                self.kit,
            )
        write(self.folder / "claim.json", dict(sample(), version=2), replace=True)
        pin(
            self.root,
            "expiry",
            inspect(self.root, "expiry", self.kit)["fingerprint"],
            "reviewer-2",
            self.kit,
        )
        self.assertEqual(record(self.root, "expiry", self.kit)[1]["previous"], old)

    def test_changed_metadata_never_executes(self):
        for item in (
            self.folder / "claim.json",
            self.folder / "guide.md",
            self.folder / "driver.json",
            self.folder / "assets/reader.py",
            self.root / "policy.txt",
            self.kit / "engine/evidence.py",
        ):
            original = item.read_bytes()
            try:
                item.write_bytes(original + b" ")
                with patch("engine.drivers.invoke") as runner:
                    self.assertEqual(self.run_gate(save=False)["outcome"], "INCONCLUSIVE")
                    runner.assert_not_called()
            finally:
                item.write_bytes(original)

    def test_reject_symlinks_wrong_root_and_path_escape(self):
        with self.assertRaises(Gap):
            select(self.root, "../expiry", self.kit)
        item = self.folder / "guide.md"
        item.rename(self.base / "guide")
        item.symlink_to(self.base / "guide")
        with self.assertRaises(Gap):
            approved(self.root, "expiry", self.kit)
        idx = self.kit / "approvals" / key(self.root) / "index.json"
        raw = parse(idx.read_bytes())
        raw["root"] = str(self.base)
        write(idx, raw, replace=True)
        with self.assertRaises(Gap):
            select(self.root, kit=self.kit)

    def test_aliased_authority_cannot_pass(self):
        (self.root / "policy.txt").unlink()
        os.link(self.root / "implementation.txt", self.root / "policy.txt")
        with self.assertRaisesRegex(Gap, "same file"):
            inspect(self.root, "expiry", self.kit)

    def test_interrupted_run_does_not_erase_history(self):
        report = self.run_gate()
        folder = self.kit / report["receipt"]
        (folder.parent / "interrupted").mkdir()
        result = timeline(self.kit, key(self.root), "expiry")
        self.assertEqual(len(result["runs"]), 1)
        self.assertEqual(result["incomplete"][0]["outcome"], "INCONCLUSIVE")

    def test_observed_identity_and_archive_tampering(self):
        with patch.dict(os.environ, CANARY_BENCH="sensitive"):
            for mode, expected in (("correct", "TESTED"), ("wrong", "VIOLATION")):
                report = self.run_gate(mode)
                self.assertEqual(report["outcome"], expected, report)
                ids = {r["id"] for record in report["attempts"].values() for r in record["attempts"]}
                self.assertEqual(len(ids), 6)
                self.assertEqual(report["identity"]["source_changed_since_review"], mode == "wrong")
        self.assertFalse(list((self.kit / "scratch").iterdir()))
        self.assertEqual(len(timeline(self.kit, key(self.root), "expiry")["runs"]), 2)
        (self.kit / report["receipt"] / "report.json").write_text("{}")
        with self.assertRaises(Gap):
            timeline(self.kit, key(self.root), "expiry")

    def test_breakages_cannot_turn_green(self):
        for mode in ("bad", "stale", "malformed", "crash", "drift", "poison"):
            with self.subTest(mode=mode):
                report = self.run_gate(mode, save=False)
                self.assertEqual(report["outcome"], "INCONCLUSIVE", report)
                self.assertNotEqual(report["attempts"]["subject"]["outcome"], "TESTED")
                self.assertFalse(list((self.kit / "scratch").iterdir()))

    def test_missing_control_disables_the_target(self):
        calls = []

        def runner(snap, spec, request, artifact):
            calls.append(spec)
            return invoke(snap, "new", request, artifact)

        result = self.run_gate(runner=runner, save=False)
        self.assertEqual(result["outcome"], "INCONCLUSIVE")
        self.assertEqual(result["attempts"]["subject"]["outcome"], "UNTESTED")
        self.assertNotIn("live", calls)

    def test_timeout(self):
        with self.assertRaisesRegex(Gap, "timed out"):
            run_process(
                [sys.executable, "-IB", "-c", "import time; time.sleep(10)"], b"", self.base, 0.1
            )

    def test_repeated_run_with_different_outcomes(self):
        step = iter(["new", "new", "wrong", "wrong", "new", "wrong"])

        def changing(snap, spec, request, artifact):
            return invoke(snap, next(step), request, artifact)

        result = self.run_gate(runner=changing, save=False)
        self.assertEqual(result["outcome"], "INCONCLUSIVE")
        self.assertIn("Unstable replay", result["reason"])


if __name__ == "__main__":
    unittest.main()
