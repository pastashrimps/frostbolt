"""Known inputs to pinned, isolated adapters. Run with the managed local interpreter."""

from pathlib import Path
from types import SimpleNamespace
import json, subprocess, sys, tempfile

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base))
from frostbolt import trials, kit


def environment():
    from unittest.mock import patch

    # Mirror Hermes' desktop relaunch. Only the managed alias of the current
    # interpreter can restore QuickJS under -IBS, even with a misleading path.
    exe = Path(sys.executable)
    site = exe.parent.parent / "lib/python3.14/site-packages"
    if exe.is_symlink() and site.is_dir() and ".hermes/installs" in str(site):
        real = exe.resolve(strict=True)
        with patch.object(sys, "executable", str(real)), patch.object(sys, "path", [str(site)]):
            assert trials.adapter_python() == exe
        with patch.object(sys, "executable", str(real)), patch.object(sys, "path", ["/tmp/site-packages"]):
            assert trials.adapter_python() == real
        with (
            patch.object(sys, "executable", str(real.parent / "different")),
            patch.object(sys, "path", [str(site)]),
        ):
            assert trials.adapter_python() == real.parent / "different"
        print("PASS · managed relaunch keeps the same interpreter and refuses unrelated package directories")


def cells():
    cell = base / "frostbolt/cell.py"
    cases = [
        ("py", "def twice(a):\n    return a*2", [5], 10),
        ("py", "def twice(a):\n    return [x.strip() for x in a]", [[" a", " b"]], ["a", "b"]),
        ("py", "def twice(a):\n    total=0\n    for n in range(a):total+=n\n    return total", [6], 15),
        ("py", "def twice(a):\n    return '-'.join(str(i*i) for i in range(a))", [3], "0-1-4"),
        ("py", "def twice(a):return a//3 + a%3 + a**2", [7], 52),
        ("py", "def twice(a):\n    return pow(a,2)", [5], 25),
        ("js", "function twice(a){return a*2}", [8], 16),
        ("js", "module.exports.twice=a=>a*2", [9], 18),
        ("py", "import os\ndef twice(a):return 5", [5], "gap"),
        ("py", "def twice(a):\n    return open('dummy')", [5], "gap"),
        ("js", "function twice(a){return process.cwd()}", [5], "gap"),
        ("py", "def twice(x):return missing", [1], "gap"),
        ("py", "def twice(a):return 'x'*10000", [1], "gap"),
        ("py", "def twice(a):return pow(3,200)", [1], "gap"),
        ("py", "def twice(a):return list(range(12000))", [1], "gap"),
        ("py", "def twice(a):return a.__class__", [1], "gap"),
        ("py", "def twice(a):return a+a", [2], 4),
        ("js", "async function twice(a){return a+a}", [2], "gap"),
    ]
    for kind, code, args, expected in cases:
        r = subprocess.run(
            [sys.executable, "-IBS", cell],
            input=json.dumps(dict(kind=kind, code=code, name="twice", args=args)),
            text=True,
            capture_output=True,
            env={"PATH": "/usr/bin:/bin"},
            cwd="/",
            timeout=6,
        )
        assert r.returncode == 0 and not r.stderr, (r.returncode, r.stderr[:200])
        row = json.loads(r.stdout)
        assert "gap" in row if expected == "gap" else row == dict(value=expected), (code, row)
    print("PASS ·", len(cases), "isolated function and resource-limit checks")


def exercises():
    source = base / "guide/practice-library"
    files = {
        p.relative_to(source).as_posix(): p.read_text()
        for p in source.rglob("*")
        if p.suffix in {".html", ".js", ".css"}
    }
    files.update(
        {
            "main.py": "def twice(x):\n    return x*2",
            "double.js": "function twice(x){return x*2}",
            "record.json": '{"name":"Fresh"}',
            "README.md": "# Guide\nThis is the guide.",
        }
    )
    tests = [
        dict(
            file="index.html",
            steps=[["fill", "#book", "Cora"], ["click", "@Add book"]],
            check=["text", "#message"],
            expect="Added Cora.",
        ),
        dict(
            file="index.html",
            steps=[["fill", "#book", "   "], ["click", "@Add book"]],
            check=["count", "#list li"],
            expect=3,
        ),
        dict(file="main.py", call="twice", args=[7], expect=14),
        dict(file="double.js", call="twice", args=[7], expect=14),
        dict(file="@targets", pointer="/name", expect="Fresh"),
        dict(file="README.md", heading="Guide"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp).resolve()
        # The proof controls also need the private wheels and bridge created
        # by the normal offline installer. An engine-only copy cannot run them.
        kit.prepare(tmp)
        targets = ["record.json"]
        flow = SimpleNamespace(
            s=dict(review=str(tmp), suite=dict(targets=targets, sha256="4" * 64)),
            core=SimpleNamespace(data=tmp),
        )

        def run(source, checks, expected):
            suite = {
                "cases": [
                    dict(
                        id="case-" + str(i),
                        **trials.validate(
                            dict(x, basis="Test every example"), "Test every example", set(source), targets
                        ),
                    )
                    for i, x in enumerate(checks)
                ]
            }
            reply = trials.execute(flow, suite, source, "7" * 64)
            assert [r["status"] for r in reply["checks"]] == expected, reply["checks"]
            assert all(r["outcome"] == "TESTED" and len(r["attempts"]) == 2 for r in reply["controls"])
            return reply["checks"]

        structured = {
            "fun.ts": "export function times(x: number): number{return x*3}",
            "books.csv": 'id,title\n1,"One, Two"\n2,Other',
            "log.ndjson": '{"key":"A"}\n{"key":"B"}',
            "config.toml": "[server]\nport = 8091",
            "labels.tsv": "code\tlabel\nus\tBook",
        }
        extra = [
            dict(file="fun.ts", call="times", args=[5], expect=15),
            dict(file="books.csv", row=0, column="title", expect="One, Two"),
            dict(file="log.ndjson", pointer="/1/key", expect="B"),
            dict(file="config.toml", pointer="/server/port", expect=8091),
            dict(file="labels.tsv", row=0, column="label", expect="Book"),
        ]
        run(structured, extra, ["TESTED"] * 5)
        run(
            structured,
            [dict(x, expect=v) for x, v in zip(extra, [5, "One", "A", 10, "Title"])],
            ["VIOLATION"] * 5,
        )
        print("PASS · TypeScript functions, quoted CSV, NDJSON, TOML and TSV detect all five mismatches")
        run(files, tests, ["TESTED"] * 6)
        run(
            {
                **files,
                "double.js": "function twice(x){return 0}",
                "main.py": "def twice(x):return x",
                "record.json": '{"name":"Wrong"}',
                "src/app.js": files["src/app.js"].replace("if (shelf.add(entry.value)) {", "if (false) {"),
            },
            tests,
            ["VIOLATION", "TESTED", "VIOLATION", "VIOLATION", "VIOLATION", "TESTED"],
        )
        print(
            "PASS · working page, Python, JavaScript, JSON and Markdown. Four seeded failures caught, two unaffected cases still passing."
        )
        run(
            {
                "index.html": '<html><body><p id="target">Here</p><script src="/missing.js"></script></body></html>'
            },
            [dict(file="index.html", steps=[], check=["text", "#target"], expect="Here")],
            ["INCONCLUSIVE"],
        )
        run(
            {"main.py": "def twice(x):return True"},
            [dict(file="main.py", call="twice", args=[1], expect=1)],
            ["VIOLATION"],
        )
        print("PASS · incomplete browser resources and typed comparison of booleans against numbers")
        page = '<html><body><input id="entry"><button id="add">Add</button><p id="out"></p><script>document.querySelector("#add").onclick=()=>document.querySelector("#out").textContent=document.querySelector("#entry").value;</script></body></html>'
        rows = [
            dict(
                file="index.html",
                steps=[["fill", "#entry", "  Dune   "], ["click", "#add"]],
                check=[mode, "#out"],
                expect="Dune",
            )
            for mode in ("text", "rawText")
        ]
        run({"index.html": page}, rows, ["TESTED", "VIOLATION"])
        run({"index.html": page.replace(".value;", ".value.trim();")}, rows, ["TESTED", "TESTED"])
        print("PASS · exact saved text detects a missing trim even when displayed text looks right")
        modules = {
            "pages/index.html": '<html><body><button id="save">Go</button><output id="answer"></output><script type="module" src="../src/app.js"></script></body></html>',
            "src/app.js": 'import { label } from "./lib/label.mjs"; document.querySelector("#save").onclick=()=>{document.querySelector("#answer").textContent=label()};',
            "src/lib/label.mjs": 'export function label(){return "Ready"}',
        }
        clicks = [
            dict(file="pages/index.html", steps=[["click", "#save"]], check=["text", "#answer"], expect="Ready")
        ]
        targets[:] = ["src/lib/label.mjs"]
        profile = trials.survey({"files": list(modules)}, targets)
        assert "static page" in profile["surfaces"] and profile["browser_pages"] == ["pages/index.html"]
        check = run(modules, clicks, ["TESTED"])[0]
        assert check["loaded"]["targets"] == 1 and set(check["loaded"]["paths"]) == set(modules)
        run({**modules, "src/lib/label.mjs": 'export function label(){return "Wrong"}'}, clicks, ["VIOLATION"])
        print("PASS · an offline page loads selected local module dependencies and detects a nested defect")
        targets[:] = ["unused.js"]
        unused = {**modules, "unused.js": "const unrelated = true;"}
        match = run(unused, clicks, ["INCONCLUSIVE"])[0]
        miss = run(unused, [{**clicks[0], "expect": "Different"}], ["INCONCLUSIVE"])[0]
        assert match["loaded"]["targets"] == miss["loaded"]["targets"] == 0
        assert match["observed"] == '"Ready"' and "did not load" in match["reason"]
        print("PASS · a page that never loads the changed script cannot validate it or trigger a correction")
        targets[:] = ["index.html"]
        vacant = run(
            {"index.html": "\ufeff\n  ", "README.md": ""},
            [
                dict(file="index.html", steps=[], check=["count", "#list li"], expect=0),
                dict(file="index.html", steps=[], check=["visible", "#warning"], expect=False),
                dict(file="README.md", lacks="Unfinished"),
            ],
            ["INCONCLUSIVE"] * 3,
        )
        assert "empty" in vacant[0]["reason"] and "no document" in vacant[2]["reason"]
        print("PASS · an empty page or document cannot earn a match just because something is absent")
        interactive = """<!doctype html><title>Reading controls</title>
        <select id="view"><option value="all">All</option><option value="done">Finished</option></select>
        <input id="search"><output id="results">Waiting</output><p id="notice" hidden>Filtered</p>
        <label><input type="checkbox" id="first">Dune</label><label><input type="checkbox" id="second">Dune</label>
        <script>
        const byId=(name)=>document.getElementById(name);
        byId("search").onkeydown=e=>{if(e.key==="Enter")byId("results").textContent="Searching   for "+e.target.value};
        byId("view").onchange=e=>byId("notice").hidden=e.target.value!=="done";
        </script>"""

        def check_ui(steps, how, selector, value):
            return dict(file="index.html", steps=steps, check=[how, selector], expect=value)

        choose = [["select", "#view", "done"]]
        actions = [
            check_ui(choose, "value", "#view", "done"),
            check_ui(choose, "visible", "#notice", True),
            check_ui(
                [["fill", "#search", "Dune"], ["press", "#search", "Enter"]], "contains", "#results", "for Dune"
            ),
            check_ui([["click", "#second"]], "checked", "#second", True),
            check_ui([["click", "#second"]], "checked", "#first", False),
            check_ui([], "checked", "#second", False),
        ]
        run({"index.html": interactive}, actions, ["TESTED"] * len(actions))
        broken = interactive.replace('e.key==="Enter"', 'e.key==="Tab"').replace(
            'value!=="done"', 'value==="done"'
        )
        broken = broken.replace(
            "</script>", 'byId("second").onchange=e=>byId("first").checked=e.target.checked;</script>'
        )
        run(
            {"index.html": broken},
            actions,
            ["TESTED", "VIOLATION", "VIOLATION", "TESTED", "VIOLATION", "TESTED"],
        )
        print(
            "PASS · keyboard, select, visibility and duplicate checkboxes, including three independent faults"
        )
        blocked = interactive.replace("</script>", 'fetch("/unavailable").catch(()=>{});</script>')
        run({"index.html": blocked}, actions[:1], ["INCONCLUSIVE"])
        print("PASS · a page requiring a forbidden browser connection cannot get a passing measurement")
        from manage import inspect_adapters

        assert inspect_adapters(tmp)
        print("PASS · the optional Check Frostbolt command exercises nine adapters plus all three proof controls without a project")


if __name__ == "__main__":
    environment()
    cells()
    exercises()
