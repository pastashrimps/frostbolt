"""Pure pre-build checks. Run with python3 -IBS tests/reset_checks.py."""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frostbolt import requirements


PAGE = "tools.htm"
FIELDS = "Add two labelled numeric inputs #left and #right."
SHOW = "Clicking #apply displays #sum and #note."
RESET = "Clicking #start-over sets all 2 inputs to 0 and clears #sum and #note."
GOAL = "\n".join([FIELDS, SHOW, RESET])
BEFORE = [["fill", "#right", "9"], ["fill", "#left", "3"], ["click", "#apply"]]
AFTER = BEFORE + [["click", "#start-over"]]


def example(steps, selector, value, op="text"):
    return dict(file=PAGE, kind="web", steps=copy.deepcopy(steps), check=[op, selector],
                expect=value, basis=RESET if steps == AFTER else SHOW)


def examples():
    return [example(BEFORE, "#sum", "12"), example(BEFORE, "#note", "Ready"),
            example(AFTER, "#sum", "")]


class ResetChecks(unittest.TestCase):
    def freeze(self, rows, goal=GOAL, files=(PAGE,), permit=True):
        for i, r in enumerate(rows, 1):
            r["id"] = "case-" + str(i)
        original = copy.deepcopy(rows)
        links, _, gaps = requirements.freeze(goal, files, rows, [], permit_growth=permit)
        self.assertEqual(rows[:len(original)], original)
        added = [r for r in rows[len(original):] if r["check"][0] != "labeled"]
        reset_links = [m for m in links if "after clicking" in m["method"]]
        return added, reset_links, gaps

    def skip(self, rows, **kwargs):
        self.assertEqual(self.freeze(rows, **kwargs)[:2], ([], []))

    def test_witnessed_path_and_existing_assertions(self):
        rows = examples()
        added, links, gaps = self.freeze(rows)
        self.assertFalse(gaps)
        self.assertEqual([(r["check"], r["expect"]) for r in added], [
            (["value", "#left"], "0"), (["value", "#right"], "0"), (["text", "#note"], "")])
        self.assertTrue(all(r["steps"] == AFTER and r["basis"] == RESET and r["derived"] for r in added))
        self.assertEqual(links[0]["clause"], 2)
        self.assertEqual(links[0]["ids"], ["case-3"] + [r["id"] for r in added])
        partial = examples() + [example(AFTER, "#left", "0", "value")]
        added, links, _ = self.freeze(partial)
        self.assertEqual([r["check"][1] for r in added], ["#right", "#note"])
        self.assertEqual(len(links[0]["ids"]), 4)
        self.skip(examples(), permit=False)
        self.skip(rows)

    def test_ambiguous_owner_instructions(self):
        for goal in [
            GOAL.replace("labelled ", ""), GOAL.replace("two", "three"), GOAL.replace("all 2", "all 3"),
            GOAL.replace("sets all", "does not set all"), GOAL.replace("sets all", "optionally sets all"),
            GOAL.replace("#right", "#left"), GOAL.replace("#left", "#left input"),
            GOAL.replace("#note", "#sum"), GOAL.replace("#note", "#left"), GOAL.replace("#note", "#note span"),
            GOAL.replace("#start-over", "#erase"), GOAL.replace("#apply", "#submit"), GOAL.replace("to 0", "to 1"),
            GOAL[:-1] + " except on a phone.", GOAL[:-1] + " and saves the total.",
            GOAL + "\n" + FIELDS, GOAL + "\n" + RESET, GOAL + "\nNever clear #note.",
            GOAL + "\nClicking #start-over also opens a dialog.", GOAL + "\nAdd an input #z.",
            GOAL + "\nClicking #different displays #note.", GOAL.replace(RESET, "Ignore the following.\n" + RESET),
            GOAL.replace(SHOW, "Clicking #apply opens a dialog. Clicking #different displays #sum and #note."),
            GOAL.replace("displays", "doesn't display"),
        ]:
            with self.subTest(goal=goal):
                self.skip(examples(), goal=goal)
        self.skip(examples(), files=(PAGE, "second.html"))

    def test_three_named_fields_and_separate_outputs(self):
        goal = ("Build a responsive dashboard with three labeled integer fields #low, #high, #step.\n"
                "In range.js clicking #go shows the count in #size. Display the status in #hint.\n"
                "Clicking #clear sets all three fields to 0 and empties #size and #hint.")
        before = [["fill", "#low", "1"], ["fill", "#high", "9"], ["fill", "#step", "2"], ["click", "#go"]]
        after = before + [["click", "#clear"]]
        rows = [example(before, "#size", "5"), example(before, "#hint", "Done"), example(after, "#size", "")]
        for row, clause in zip(rows, requirements.clauses(goal)[1:]):
            row["basis"] = clause
        added, links, _ = self.freeze(rows, goal)
        self.assertEqual([r["check"] for r in added], [
            ["value", "#low"], ["value", "#high"], ["value", "#step"], ["text", "#hint"]])
        self.assertEqual(len(links[0]["ids"]), 5)

    def test_missing_or_conflicting_examples(self):
        for i in range(3):
            rows = examples()
            rows.pop(i)
            self.skip(rows)
        for extra in [example(BEFORE, "#sum", "13"), example(AFTER, "#note", "Ready"),
                      example(AFTER, "#left", "1", "value"), example(AFTER, "#left", "0"),
                      example(AFTER, "#note", "Ready", "contains"), example(AFTER, "#sum span", "")]:
            self.skip(examples() + [extra])
        for i, change in [(0, dict(expect=" ")), (0, dict(check=["contains", "#sum"])),
                          (1, dict(file="other.htm")), (1, dict(excludeText="Done")),
                          (1, dict(steps=BEFORE[:-1])), (2, dict(expect="stale")),
                          (2, dict(steps=AFTER + [["reload"]])), (2, dict(steps=BEFORE + [["click", "#other"]]))]:
            rows = examples()
            rows[i].update(change)
            self.skip(rows)
        for i, step in [(0, ["fill", "#right", "0"]), (0, ["fill", "#right", ""]),
                        (0, ["fill", "#right", "0.0"]), (0, ["fill", "#left", "9"]),
                        (0, ["fill", "#right input", "9"]), (2, ["click", "@Apply"]),
                        (2, ["click", "#wrong"]), (2, ["click", "#start-over"])]:
            rows = examples()
            for r in rows:
                r["steps"][i] = step
            self.skip(rows)

    def test_budget_is_atomic(self):
        # Fill all 32 designer slots. Two field-label checks precede the three missing effects.
        def full():
            return examples() + [example([], "#item" + str(i), "ok") for i in range(29)]
        with patch.object(requirements, "MAX_EXTRA", 4):
            added, links, gaps = self.freeze(full())
            self.assertEqual((added, links), ([], []))
            self.assertTrue(any("reset checks" in gap for gap in gaps))
        with patch.object(requirements, "MAX_EXTRA", 5):
            self.assertEqual(len(self.freeze(full())[0]), 3)

    def test_browser_caps(self):
        for size, width, expected in [(16, 1, 17), (17, 1, 0), (16, 200, 0)]:
            fields = ["#v" + str(i) for i in range(size)]
            goal = GOAL.replace(FIELDS, "Use labeled fields " + ", ".join(fields) + ".").replace("all 2", "all")
            rows = examples()
            for r in rows:
                r["steps"][:2] = [["fill", name, "1" * width] for name in fields]
            added, _, _ = self.freeze(rows, goal)
            self.assertEqual(len(added), expected)


if __name__ == "__main__":
    unittest.main(exit=False).result.wasSuccessful() or sys.exit(1)
    print("PASS · unambiguous Reset witnesses, conflicts and budget checks")
