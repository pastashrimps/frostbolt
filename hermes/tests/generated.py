"""Synthetic end-to-end test creation and correction. No user checkout, registration or credentials."""

from pathlib import Path
import json, os, sys, tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from exercise import Fixture, Flow, Store, Refused
from frostbolt import project

BASIS = "clamp_score"
GOAL = "Clamp integer scores to the range 0–100 with clamp_score(score) in main.py. Preserve in-range values."
WRONG = "def clamp_score(score):\n    return min(100,score)\n"
RIGHT = "def clamp_score(score):\n    return max(0, min(100,score))\n"
CASES = [
    dict(file="main.py", basis="range 0–100", call=BASIS, args=[i], expect=o)
    for i, o in [(-1, 0), (11, 11), (100, 100), (149, 100)]
]


class Tester(Fixture):
    advisory = True

    def __init__(self):
        super().__init__()
        self.answers.update(
            research=dict(plan="Clamp scores with clamp_score(score) in main.py.", markers=[BASIS]),
            catchup=dict(fact="The private score module starts empty."),
            design=dict(
                review="Check both bounds and keep valid scores unchanged.",
                counterexample="A cap alone lets negative scores through.",
                blocking=False,
            ),
            review=dict(
                specification=dict(
                    summary="The corrected function clamps scores at both ends and keeps the interior example unchanged.",
                    violations=[],
                    suggestions=[],
                ),
                standards=dict(
                    summary="One standalone Python function. No additional files or dependencies.",
                    violations=[],
                    suggestions=[],
                ),
                limits=["Only integer inputs were exercised."],
            ),
            tests=dict(tests=CASES, limits=["Integer examples only."]),
            build=WRONG,
            correct=dict(files={"main.py": RIGHT}),
        )

    def run(self, flow, assignment, worker):
        if assignment["role"] == "correct":
            assert all(
                (Path(flow.view["project"]) / n).read_text() == project.original(flow.s)[n]
                for n in flow.view["targets"]
            )
        return super().run(flow, assignment, worker)


def main():
    home = Path.home() / ".hermes"
    home.mkdir()
    db = Store(home)
    f = Tester()

    def chat(session, text, phase):
        msg = Flow(home, session, f).command(text)
        v, s = db.load(session)
        assert v and v["phase"] == phase and ("Frostbolt paused" not in msg or phase == "hold"), (
            msg[:1200],
            v and v["phase"],
            v and v.get("attention"),
        )
        assert not v.get("exported")
        return v

    def stop(session, v):
        chat(session, "stop " + v["code"], "closed")

    def reject(text):
        try:
            project.parse_start(text)
        except Refused:
            return
        raise AssertionError(text)

    reject("autopilot Change an original project.\nWorkspace: /tmp")
    reject("autopilot Setup\nTesting: source")
    reject("autopilot Setup\nHandoffs: manual")
    reject("start A project\nRepairs: forever")
    v = chat("pilot", "autopilot python " + GOAL, "decision")
    assert v["correction"]["outcome"] == "Passed" and len(v["trialDrafts"]) == 2
    assert [r["examples"]["passed"] for r in v["trialDrafts"]] == [3, 4]
    assert [r["examples"]["passed"] for r in v["proof"]] == [0, 4, 4]
    assert v["testSuite"]["origin"] == "Test designer"
    assert [w["role"] for w in v["workers"]] == [
        "catchup",
        "research",
        "tests",
        "design",
        "build",
        "correct",
        "review",
    ]
    assert len({w["host"] for w in v["workers"]}) == 7
    assert v["choices"][0] == "accept-gaps" and "accept" not in v["choices"]
    assert v["reports"][-1]["examples"]["outcome"] == "TESTED"
    assert v["procedure"]["mode"] == "generated" and v["feature"]
    ice = v["reports"][-1]["features"][0]
    print("FEATURE",v["result"]["outcome"],ice,flush=True)
    assert v["result"]["outcome"]=="TESTED" and ice["controls"]=="TESTED" and ice["native"]["passed"]==4
    assert ice["coverage"]==dict(required=4,observed=4,replays=2) and ice["current"] and ice["complete"]
    assert v["reports"][-1]["incomplete"] and "Integer examples only." in v["procedure"]["limits"]
    assert ice["seal_sha256"] in Flow(home, "pilot", f).command("procedure")
    assert (Path(v["project"]) / "main.py").read_text() == RIGHT
    assert all(not x.name.startswith("test") for x in Path(v["project"]).iterdir())
    results = [r["examples"] for r in v["proof"] + v["trialDrafts"]]
    assert len({r["run"] for r in results}) == 5 and len({r["suite"] for r in results}) == 1
    assert all(len(row["controls"][0]["attempts"]) == 2 for row in results)
    assert all(
        k in Flow(home, "pilot", f).command("tests")
        for k in ["Frozen cases", "clamp_score(-1)", "3/4 passed", "4/4 passed"]
    )
    assert next(p for p in f.packets if p["role"] == "correct")["reproducible_failures"][0]["id"] == "case-1"
    assert "test_examples" in next(p for p in f.packets if p["role"] == "design")
    file = Path(v["proof"][-1]["examplesRecord"])
    file.write_text("{}")
    assert "receipt changed" in Flow(home, "pilot", f).command("accept-gaps " + v["code"])
    v = chat("pilot", "retest " + v["code"], "decision")
    assert v["reports"][-1]["examples"]["run"] not in {r["run"] for r in results}
    assert v["result"]["outcome"]=="TESTED" and v["reports"][-1]["features"][0]["run"]!=ice["run"]
    assert v["reports"][-1]["examples"]["outcome"] == "TESTED"
    frozen = Path(v["testSuite"]["path"])
    original = frozen.read_bytes()
    frozen.write_text("{}")
    assert "frozen test file changed" in Flow(home, "pilot", f).command("accept-gaps " + v["code"])
    frozen.write_bytes(original)
    stop("pilot", v)
    print(
        "PASS · one-message private build, four examples, before/after correction, independent QA, tamper checks and fresh retest"
    )
    f = Tester()
    f.answers["correct"] = {"files": {"main.py": "def clamp_score(score):\n    return max(0,score)\n"}}
    v = chat("bad", "autopilot python " + GOAL, "decision")
    assert v["correction"]["outcome"] == "Unresolved" and v["proof"][-1]["examples"]["failed"] == ["case-1"]
    assert (
        sum(w["role"] == "correct" for w in v["workers"]) == 1
        and (Path(v["project"]) / "main.py").read_text() == WRONG
    )
    assert "accept" not in v["choices"] and v["result"]["violations"]
    stop("bad", v)
    f = Tester()
    f.answers["correct"] = {"files": {"tests.py": "pass"}}
    v = chat("scope", "autopilot python " + GOAL, "hold")
    # A tracked new subject starts with the single blank byte required by the Iceblock registry.
    assert (Path(v["project"]) / "main.py").read_bytes()==b"\n" and not (Path(v["project"]) / "tests.py").exists()
    stop("scope", v)
    f = Tester()
    f.answers["design"] = {**f.answers["design"], "blocking": True}
    v = chat("block", "autopilot python " + GOAL, "objection")
    assert not v["proof"] and not v["trialDrafts"]
    stop("block", v)
    print(
        "PASS · unresolved corrections cannot regress a pass, exceed scope, retry forever or suppress an objection"
    )
    f = Tester()
    v = chat("manual", "start python " + GOAL + "\nRepairs: manual", "approval")
    assert v["testSuite"]["origin"] == "Test designer"
    v = chat("manual", "approve " + v["code"], "decision")
    assert not v["trialDrafts"] and v["proof"][-1]["examples"]["outcome"] == "VIOLATION"
    assert v["result"]["outcome"]=="VIOLATION" and v["witness"]=="case-1" and "repair" in v["choices"]
    stop("manual", v)
    v = chat("off", "start python " + GOAL + "\nTesting: source", "approval")
    v = chat("off", "approve " + v["code"], "decision")
    assert not v["trialDrafts"] and v["testSuite"]["origin"] == "File checks" and v["sourceOnly"]
    assert not any(w["role"] in ("tests", "correct") for w in v["workers"])
    stop("off", v)
    folder = Path.home() / "Documents" / "Score"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "main.py").write_text(WRONG)
    (folder / ".env").write_text("DEMO_ONLY=excluded")
    for session, phase in [("qa", "decision"), ("diagnose", "findings")]:
        v = chat(session, session + " " + GOAL + "\nCopy from: " + str(folder), phase)
        print(
            session,
            [w["role"] for w in v["workers"]],
            v["proof"][-1]["examples"]["outcome"],
            v["testSuite"]["origin"],
        )
        assert v["proof"][-1]["examples"]["outcome"] == "VIOLATION"
        sequence=[w["role"] for w in v["workers"]]
        if session=="qa":
            assert sequence in (["tests","catchup","review"],["tests","review"]) and v["result"]["outcome"]=="VIOLATION"
        else:assert sequence[-2:]==["tests","diagnose"]
        assert all(w["role"] != "correct" for w in v["workers"])
        assert ".env" not in v["files"] and (folder / "main.py").read_text() == WRONG
        stop(session, v)
    print(
        "PASS · no-write QA and diagnosis create their own examples. Source and manual repair settings honored."
    )
    f = Tester()
    f.answers["tests"] = {
        "tests": [
            dict(CASES[0], shell="omitted"),
            dict(CASES[0], file="../main.py"),
            dict(CASES[0], basis="an invented requirement"),
            dict(CASES[0], call="module.attr"),
        ]
    }
    f.answers["build"] = RIGHT
    v = chat("unfit", "autopilot python " + GOAL, "decision")
    assert v["testSuite"]["origin"] == "File checks" and len(v["testSuite"]["limits"]) >= 4
    assert "accept" not in v["choices"] and not v.get("correction")
    stop("unfit", v)
    assert sum(w["role"] == "tests" for w in v["workers"]) == 2
    print("PASS · ungrounded, unscoped and unsupported tests cannot grant verification")
    f = Tester()
    files = ["data/cards/" + str(i) + ".json" for i in range(13)]
    f.answers["research"] = dict(
        plan="Build 13 book cards containing the label Ready.", files=files, markers=["Ready"]
    )
    f.answers["tests"] = dict(tests=[dict(file="@targets", pointer="/label", expect="Ready", basis="Ready")])
    f.answers["build"] = {"files": {k: json.dumps(dict(id=i, label="Ready")) for i, k in enumerate(files)}}
    v = chat(
        "tree",
        "autopilot project Create thirteen JSON book cards. Give every card the label Ready.",
        "decision",
    )
    assert v["outlineRun"] and len(v["files"]) == 13 and len(v["diff"]) == 13
    assert v["proof"][-1]["examples"]["passed"] == 1 and v["testSuite"]["profile"]["focus"] == 13
    assert v["testSuite"]["cases"][0]["file"] == "@targets"
    assert v["procedure"]["examples"]==13 and v["result"]["outcome"]=="TESTED"
    assert len(db.snapshot("tree")["history"]) == 2 and not v.get("exported")
    stop("tree", v)

    class MalformedOnce(Tester):
        count = 0

        def run(self, flow, assignment, worker):
            if assignment["role"] == "tests":
                self.count += 1
                self.answers["tests"] = {
                    "tests": [CASES[0], dict(CASES[0], expect=5)] if self.count == 1 else CASES
                }
            return super().run(flow, assignment, worker)

    f = MalformedOnce()
    v = chat("fallback", "start python " + GOAL, "approval")
    assert f.count == 2 and len(v["testSuite"]["cases"]) == 4
    assert "Conflicting" in next(p for p in f.packets if p.get("test_feedback"))["test_feedback"][0]
    stop("fallback", v)
    print("PASS · multi-file layout to 13-file build and one corrected test plan after conflicting predictions")
    f = Tester()
    f.answers["build"] = "import math\n" + RIGHT
    v = chat("imports", "autopilot python " + GOAL, "decision")
    assert v["proof"][-1]["examples"]["outcome"] == "INCONCLUSIVE" and not v.get("correction")
    stop("imports", v)
    print("PASS · no file access through an import or correction based on inconclusive evidence")
    f = Tester()
    before = '<!doctype html><html><head><title>Book list</title></head><body><input id="book"><button>Add book</button><ul id="list"></ul></body></html>'
    after = before.replace(
        "</body>",
        '<script>document.querySelector("button").onclick=function(){const name=document.querySelector("#book").value.trim();if(!name)return;const li=document.createElement("li");li.textContent=name;document.querySelector("#list").append(li)}</script></body>',
    )
    f.answers.update(
        research=dict(
            plan="Use #book and Add book to append a trimmed nonblank title to an empty #list.",
            markers=["Add book"],
        ),
        tests=dict(
            tests=[
                dict(
                    file="index.html",
                    basis="Add book",
                    steps=[["fill", "#book", t], ["click", "@Add book"]],
                    check=["count", "#list li"],
                    expect=e,
                )
                for t, e in [("Dune", 1), ("   ", 0)]
            ]
        ),
        build=before,
        correct=dict(files={"index.html": after}),
    )
    v = chat(
        "web",
        "autopilot web Add book app. Add nonblank titles to the empty list. Reject whitespace.",
        "decision",
    )
    assert v["testSuite"]["adapters"] == ["Offline Chromium"]
    assert v.get("correction", {}).get("outcome") == "Passed", v["trialDrafts"][0]["examples"]
    assert (
        v["proof"][-1]["examples"]["passed"] == 2 and (Path(v["project"]) / "index.html").read_text() == after
    )
    assert v["result"]["outcome"]=="TESTED",v["reports"][-1]["features"]
    stop("web", v)
    print(
        "PASS · offline browser catches inert button, validates one automatic repair and replays both positive and blank-title controls"
    )

    folder = Path.home() / "Documents" / "One script"
    folder.mkdir(parents=True)
    (folder / "index.html").write_text(before.replace("</body>", '<script src="app.js"></script></body>'))
    initial_script = "// Initial button handler\n"
    (folder / "app.js").write_text(initial_script)
    (folder / "other.js").write_text(initial_script)
    fixed_script = after.split("<script>")[1].split("</script>")[0]
    for name in ["app.js", "other.js"]:
        f.answers["research"].update(targets=[name], markers=["querySelector"])
        f.answers["build"] = {"files": {name: 'document.querySelector("button").onclick=()=>{};'}}
        f.answers["correct"] = {"files": {name: fixed_script}}
        v = chat(
            "asset-" + name,
            "autopilot Add book should append nonblank titles and reject spaces. Edit only "
            + name
            + ".\nCopy from: "
            + str(folder),
            "decision",
        )
        assert v["testSuite"]["profile"]["browser_pages"] == ["index.html"]
        latest = v["proof"][-1]["examples"]
        assert latest["checks"][0]["loaded"]["count"] == 2
        if name == "app.js":
            assert v["correction"]["outcome"] == "Passed" and latest["passed"] == 2
            assert latest["checks"][0]["loaded"]["targets"] == 1
        else:
            assert not v.get("correction") and latest["outcome"] == "INCONCLUSIVE"
            assert not any(w["role"] == "correct" for w in v["workers"])
            assert latest["checks"][0]["loaded"]["targets"] == 0
        assert (folder / name).read_text() == initial_script
        stop("asset-" + name, v)
    print("PASS · only the script served by the page is eligible for automatic draft correction")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="fb-generated-") as d:
        os.environ["HOME"] = str(Path(d).resolve())
        main()
