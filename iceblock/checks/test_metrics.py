"""Reject self-grading shortcuts. Score complete planned ledgers via the CLI."""

import hashlib, json, subprocess, tempfile, unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]


class Scores(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory(dir=KIT / "scratch")
        self.addCleanup(area.cleanup)
        self.root = Path(area.name)
        self.labels = self.root / "plan.json"
        self.observed = self.root / "trials.json"
        self.rows = []
        self.study = {"format": "iceblock-labels/1", "cases": []}
        self.trials = {
            "format": "iceblock-observations/1",
            "model": "local",
            "tokenizer": "local-v1",
            "rows": self.rows,
        }

    def add(self, gold, got, complete=True, evidence=True, amount=60, wrong=False):
        name = "case-" + str(len(self.study["cases"]))
        stamp = dict(id=name, outcome=gold, witness=3 if gold == "VIOLATION" else None)
        self.study["cases"].append(stamp)
        if got is None:
            return
        self.rows.append(
            dict(
                id=name,
                outcome=got,
                witness=(5 if wrong else 3) if got == "VIOLATION" else None,
                complete=complete,
                evidence=evidence,
                input_tokens=amount,
                output_tokens=10,
            )
        )

    def run_cli(self, *args, code=0):
        proc = subprocess.run(
            [KIT / "bin/iceblock", "metrics", *args, "--json"],
            capture_output=True,
            cwd=self.root,
            timeout=30,
        )
        self.assertEqual(proc.returncode, code, repr(proc.stdout[:420]) + repr(proc.stderr[:420]))
        return json.loads(proc.stdout)

    def grade(self, code=0, sha=None):
        self.labels.write_text(json.dumps(self.study))
        self.observed.write_text(json.dumps(self.trials))
        h = hashlib.sha256(self.labels.read_bytes()).hexdigest()
        return self.run_cli(
            "--labels", self.labels, "--sha256", sha or h, "--trials", self.observed, code=code
        )

    def test_mixed_quality_and_token_denominator(self):
        self.add("TESTED", "TESTED")
        self.add("VIOLATION", "TESTED")
        self.add("TESTED", "VIOLATION")
        self.add("VIOLATION", "VIOLATION", wrong=True)
        self.add("VIOLATION", "VIOLATION")
        self.add("INCONCLUSIVE", "INCONCLUSIVE", complete=False)
        self.add("TESTED", "TESTED", evidence=False)
        self.add("UNTESTED", "TESTED")
        r = self.grade()
        for k, v in dict(
            attempts=8,
            false_passes=2,
            false_alarms=1,
            missed_defects=1,
            unsubstantiated_defects=1,
            incomplete=2,
            unsupported_passes=3,
            successful=2,
            correct_decisions=3,
            tokens=560,
            tokens_per_success=280.0,
        ).items():
            self.assertEqual(r[k], v, k)
        self.assertNotIn("outcome", r)

    def test_missing_trials_costs_and_denominators(self):
        self.add("VIOLATION", None)
        self.add("UNTESTED", "UNTESTED", complete=False)
        r = self.grade()
        self.assertEqual(r["incomplete"], 2)
        self.assertEqual(r["missed_defects"], 1)
        self.assertIsNone(r["tokens"])
        self.assertIsNone(r["tokens_per_success"])
        self.assertIsNone(r["tokens_per_correct_decision"])
        self.assertEqual(r["missing_trials"], 1)

    def test_ledger_rejects_ambiguous_invented_or_mixed_scores(self):
        self.add("TESTED", "TESTED")
        self.grade(2, "f" * 64)
        self.rows.append(self.rows[0])
        self.grade(2)
        self.rows.pop()
        for field, value in (
            ("input_tokens", -1),
            ("input_tokens", True),
            ("evidence", "yes"),
            ("output_tokens", None),
            ("outcome", "GREEN"),
            ("id", "foreign"),
        ):
            saved = self.rows[0][field]
            self.rows[0][field] = value
            self.grade(2)
            self.rows[0][field] = saved
        self.rows[0]["model"] = "unrelated"
        self.grade(2)

    def test_wrong_scope_returns_no_fabricated_rates(self):
        r = self.run_cli(str(self.root), "--feature", "unknown")
        self.assertEqual(r["attempts"], 0)
        self.assertIsNone(r["false_passes"])
        self.assertIsNone(r["missed_defects"])
        self.assertIsNone(r["tokens_per_success"])


if __name__ == "__main__":
    unittest.main()
