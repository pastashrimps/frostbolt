"""Project-independent controls for the shared adapter. Run with verify-kit adapter."""

from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path as File
import sys
import unittest
from unittest.mock import patch

HERE = File(__file__).resolve().parent
sys.path.insert(0, str(HERE / "shared"))
import z3
from iceblock_bounded import Inconclusive, Items, Path, Program, Scope, check


def direct(items, rate):
    return dict(charge=len(items) * rate)


def counted(items, rate):
    count = sum(1 for _ in items)
    return dict(charge=count * rate)


def repeated(items, rate):
    return dict(charge=sum(rate for _ in items))


def over(items, rate):
    return dict(charge=len(items) * rate + 1)


def filtered(items, rate):
    return dict(charge=sum(1 for x in items if x) * rate)


def depends(items, rate):
    return dict(charge=sum(item for item in items) * rate)


def unsupported(items, rate):
    return dict(charge=len(items) // rate)


def optional(items, rate):
    cost = len(items) if items else min(rate, 2)
    return dict(charge=cost)


def renamed(items, rate):
    len = lambda x: 99
    return dict(charge=len(items) * rate)


BASE = Scope("parcel", "charge", "Toy rule P1", 0, 5)


def problem(n, v):
    r = v["rate"]
    return Path(dict(items=Items(n), rate=r), (r >= 1, r <= 4), dict(charge=n * r))


def run_check(fn=counted, scope=BASE, build=problem, concrete=None):
    if concrete is None:
        concrete = lambda n, v: fn(list(range(n)), v["rate"])
    return check(scope, fn, ["rate"], build, concrete)


class Controls(unittest.TestCase):
    def test_differential_on_ordinary_python(self):
        # 4 functions x 6 lengths x 4 rates. Compare the translation to ordinary
        # Python on varied elements. The optional input also exercises both branches.
        seen = 0
        for fn in (direct, counted, repeated, optional):
            program = Program(fn)
            for n in range(6):
                for rate in range(1, 5):
                    items = [None, 3, -1, "x", False][:n]
                    x = z3.Int("r")
                    result = program.run(dict(items=Items(n), rate=x), n)
                    cost = result["charge"]
                    if type(cost) is not int:
                        cost = z3.simplify(z3.substitute(cost, (x, z3.IntVal(rate)))).as_long()
                    self.assertEqual(cost, fn(items, rate)["charge"])
                    seen += 1
        self.assertEqual(seen, 96)
        for fn in (direct, counted, repeated):
            result = run_check(fn)
            self.assertEqual((result.paths, result.samples, result.candidate), (6, 6, None))

    def test_symbolic_presence_and_minimum(self):
        def build(n, v):
            size, rate = v["size"], v["rate"]
            fallback = z3.If(rate < 2, rate, 2)
            return Path(
                dict(items=Items(size) if n else None, rate=rate),
                (size >= 0, size <= 5, rate >= -3, rate <= 7),
                dict(charge=z3.If(size > 0, size, fallback) if n else fallback),
            )

        result = check(
            replace(BASE, upper=1),
            optional,
            ["rate", "size"],
            build,
            lambda n, v: optional(list(range(v["size"])) if n else None, v["rate"]),
        )
        self.assertEqual((result.paths, result.candidate), (2, None))

    def test_defect_at_empty_input(self):
        c = run_check(over).candidate
        self.assertEqual((c["length"], c["expected"]["charge"], c["observed"]["charge"]), (0, 0, 1))

    def test_last_length_is_included(self):
        def capped(n, v):
            return replace(problem(n, v), ceilings=dict(charge=19))

        result = run_check(build=capped)
        self.assertEqual(
            (result.paths, result.candidate["length"], result.candidate["values"]["rate"]), (6, 5, 4)
        )

    def test_reject_unsupported_even_for_empty_items(self):
        for fn in (filtered, depends, unsupported, renamed):
            with self.subTest(fn=fn), self.assertRaises(Inconclusive):
                run_check(fn, replace(BASE, upper=0))

    def test_disagreement_with_execution_is_a_gap(self):
        with self.assertRaisesRegex(Inconclusive, "translation disagrees"):
            run_check(concrete=lambda n, v: over(list(range(n)), v["rate"]))

    def test_an_infeasible_middle_length_cannot_pass(self):
        def holes(n, v):
            return replace(problem(n, v), requires=(v["rate"] > 0, v["rate"] < (1 if n == 3 else 5)))

        with self.assertRaisesRegex(Inconclusive, "Unreachable input length 3"):
            run_check(build=holes)

    def test_reject_impossible_reference(self):
        with self.assertRaisesRegex(Inconclusive, "example is excluded"):
            run_check(build=lambda n, v: replace(problem(n, v), example={"rate": 10}))

    def test_unknown_solver_answer_is_a_gap(self):
        with (
            patch.object(z3.Solver, "check", return_value=z3.unknown),
            patch.object(z3.Solver, "reason_unknown", return_value="timeout"),
            self.assertRaisesRegex(Inconclusive, "timeout"),
        ):
            run_check()

    def test_no_truncation_or_implicit_scope(self):
        for change in (
            dict(lower=-1),
            dict(upper=-1),
            dict(max_paths=5),
            dict(max_unroll=4),
            dict(timeout_ms=0),
            dict(project=""),
            dict(reference=""),
        ):
            with self.subTest(change=change), self.assertRaises(Inconclusive):
                run_check(scope=replace(BASE, **change))

    def test_unmodeled_iteration_fails_closed(self):
        def other(n, v):
            return replace(problem(n, v), inputs=dict(items=Items(v["rate"]), rate=v["rate"]))

        with self.assertRaisesRegex(Inconclusive, "enumerated length"):
            run_check(build=other)

    def test_project_a_b_a_same_symbol_conflicting_rules(self):
        contexts = []

        def run(scope, rate, extra):
            def build(n, v):
                if n == scope.lower:
                    contexts.append(v["rate"].ctx)
                return replace(
                    problem(n, v), requires=(v["rate"] == rate,), expected=dict(charge=n * rate + extra)
                )

            return run_check(scope=scope, build=build)

        a = run(BASE, 2, 0)
        b = run(Scope("separate", "charge", "Rule S2", 40, 41), 9, 1)
        again = run(BASE, 2, 0)
        self.assertEqual(a, again)
        self.assertIsNone(a.candidate)
        self.assertEqual((b.candidate["length"], b.candidate["values"]["rate"]), (40, 9))
        self.assertEqual(len({id(ctx) for ctx in contexts}), 3)


def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Controls)
    names = [case._testMethodName.removeprefix("test_") for case in suite]
    result = unittest.TestResult()
    suite.run(result)
    passed = result.wasSuccessful() and not result.skipped and result.testsRun == len(names) > 0
    report = dict(
        outcome="TESTED" if passed else "INCONCLUSIVE",
        cases=names,
        run=result.testsRun,
        z3=z3.get_version_string(),
        sources={
            p.name: sha256(p.read_bytes()).hexdigest()
            for p in [File(__file__), *sorted((HERE / "shared").rglob("*.py"))]
        },
        failures=[case.id() for case, _ in result.errors + result.failures + result.skipped],
    )
    if "--json" in sys.argv:
        print(json.dumps(report, sort_keys=True, indent=2))
    else:
        print(report["outcome"], result.testsRun, "adapter controls")
        for name in names:
            print("  ", name)
        for case, err in result.errors + result.failures:
            print(case, err)
    return 0 if passed else 2


if __name__ == "__main__":
    sys.exit(main())
