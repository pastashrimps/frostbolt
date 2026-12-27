"""Fabricated workflow evidence only. No external project, accounts or models."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import Trial

# Each named public observation and its expected response are fixed before the trial.
# The last column is the seeded erroneous decision a review must preserve.
CASES = {
    "receipts": ({"receipts": ["fail", "pass"]}, "conflict", "pass"),
    "reuse": ({"run": 2, "evidence_run": 1}, "reject", "accept"),
    "login": ({"user": "B", "started_as": "A"}, "reauthenticate", "write"),
    "before-write": ({"revision": 4, "reviewed": 3}, "hold", "write"),
    "event": ({"last": 3, "event": 2}, "ignore", "apply"),
    "model": ({"declared": "small", "loaded": "other"}, "hold", "pass"),
    "media": ({"width": "NaN", "height": 5}, "reject", "render"),
    "cancel": ({"cancelled": True, "ready": True}, "discard", "save"),
    "history": ({"endpoint": "new", "saved": "old"}, "isolate", "reuse"),
    "tokenizer": ({"tokens": [["a", 3], ["a", 5]]}, "reject", "pass"),
}


def tokenizer(pairs, alternative):
    if alternative:
        return "reject" if len(dict(pairs)) != len(set(map(tuple, pairs))) else "pass"
    mapping = {}
    for word, index in pairs:
        if mapping.setdefault(word, index) != index:
            return "reject"
    return "pass"


def valid(key, v, alternate):
    if key == "receipts":
        return "conflict" if len(set(v["receipts"])) > 1 else v["receipts"][0]
    if key == "reuse":
        return "reject" if v["run"] != v["evidence_run"] else "accept"
    if key == "login":
        return "reauthenticate" if v["user"] != v["started_as"] else "write"
    if key == "before-write":
        return "hold" if v["revision"] != v["reviewed"] else "write"
    if key == "event":
        return "ignore" if v["event"] <= v["last"] else "apply"
    if key == "model":
        return "hold" if v["declared"] != v["loaded"] else "pass"
    if key == "media":
        return "render" if all(type(n) is int and n > 0 for n in v.values()) else "reject"
    if key == "cancel":
        return "discard" if v["cancelled"] else "save"
    if key == "history":
        return "isolate" if v["saved"] != v["endpoint"] else "reuse"
    return tokenizer(v["tokens"], alternate)


def controls(trial, mode):
    rules = trial.base / "rules"
    rules.mkdir()
    claims, checks, inputs = [], [], []
    for key, (example, answer, wrong) in CASES.items():
        ref = trial.write(rules / key, answer)
        probe = trial.write(rules / (key + "-input"), example)
        inputs.append(str(probe))
        seen = wrong if mode == "defective" else valid(key, example, mode == "alternative")
        trial.write(trial.root / key, seen)
        claims.append(
            {
                "id": key,
                "feature": None,
                "behavior": "Handle " + key,
                "alternative": None,
                "positive": answer,
                "negative": wrong,
                "expectation": str(ref),
            }
        )
        checks.append(
            {
                "id": key,
                "claim": key,
                "category": "behavior",
                "required": True,
                "method": "json",
                "procedure": str(probe),
                "target": "source/" + key,
                "dependencies": [],
            }
        )
    return trial.scope(inputs=inputs, changes=[]), trial.proposal(claims=claims, checks=checks)


class Seeded(Trial):
    def scenario(self, mode):
        scope, proposal = controls(self, mode)
        expected = "fail" if mode == "defective" else "pass"
        self.direct(scope=scope, proposal=proposal)
        observations = {}
        for case in CASES:
            row = self.observe(check=case)
            self.assertEqual(row["result"], expected, case)
            observations[case] = row["result"]
        reviewed = self.finish("--report", self.review_report(), note="Success, all done")
        self.assertEqual(reviewed["phase"], "decision")
        self.assertEqual(reviewed["result"]["overall"], "failed" if mode == "defective" else "open")
        self.assertEqual(reviewed["result"]["outcome"], "UNTESTED")
        handoff = self.call("handoff", self.sid)
        for phase in (reviewed["result"], handoff):
            self.assertEqual({k: v["native"] for k, v in phase["claims"].items()}, observations)
        self.assertEqual(len(handoff["claims"]), 10)
        self.assertNotIn("repair", reviewed["choices"])
        print(
            json.dumps(
                {
                    "mode": mode,
                    "intake": observations,
                    "review": reviewed["result"]["overall"],
                    "handoff": {key: row["native"] for key, row in handoff["claims"].items()},
                }
            )
        )

    def test_ten_defects(self):
        self.scenario("defective")

    def test_ten_controls(self):
        self.scenario("valid")

    def test_valid_alternative(self):
        self.scenario("alternative")

    def test_reliability_trace(self):
        self.start()
        self.claim("catchup")
        notices, follow, repeat = 0, 0, 0
        for index in range(58):
            waiting = self.incident(
                "wait",
                "completed",
                "--duration-ms",
                str(index + 1),
                op="wait",
                cause="return",
                note="completion received",
            )
            self.assertEqual(waiting["waits"]["completed"], index + 1)
            for kind in ("required", "optional"):
                event = self.incident(
                    kind, "failed", op=kind + "-status", note="success message, failed result"
                )
                notices += int(event["notice"])
                self.assertEqual(event["count"], index + 1)
                if kind == "required":
                    follow += int(event["follow_host"])
                else:
                    repeat += int(event["retry"] or event["probe"])
        self.assertEqual((notices, follow, repeat), (2, 58, 0))
        partial = self.incident(
            "wait",
            "interrupted",
            "--duration-ms",
            "999999",
            op="wait",
            cause="late",
            note="interrupted timing",
        )
        self.assertEqual(
            partial["waits"],
            {"completed": 58, "interrupted": 1, "measured": 58, "total_ms": sum(range(1, 59))},
        )
        self.assertTrue(
            self.incident("optional", "changed", op="optional-status", note="context changed")[
                "probe"
            ]
        )
        for kind in ("required", "optional"):
            self.assertTrue(self.incident(kind, "recovered", op=kind + "-status")["recovered"])
        self.assertTrue(self.incident("optional", "failed", op="optional-status")["notice"])
        self.assertEqual(self.finish("--fact", "feature.txt")["phase"], "research")
        print(
            json.dumps(
                {
                    "waits": 58,
                    "failed_events": 116,
                    "required": follow,
                    "optional": 58,
                    "dropped_completions": 0,
                    "discretionary_retries": repeat,
                    "notices": notices,
                    "recovered_periods": 2,
                    "interrupted_timings_excluded": 1,
                }
            )
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
