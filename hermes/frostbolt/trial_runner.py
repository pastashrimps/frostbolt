"""Execute a sealed data-only test suite, in an isolated interpreter outside the project.

No project paths enter subprocess arguments. Observed values are compared in the
controller. Only dedicated child adapters see selected source text and inputs.
"""

from __future__ import annotations
from collections import defaultdict
from pathlib import Path
import hashlib
import csv
import io
import tomllib
import json
import re
import secrets
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import source_probe as sp
import source_rules

BROWSER = {
    "tools/node-26.15.1-darwin-arm64/bin/node": "7bc30ef77e903a8c55b5a37593066215598f18069d0f054d4b90db5011749470",
    "hermes-agent/node_modules/.pnpm/playwright-core@1.65.0/node_modules/playwright-core": "21416ac9bdf5a24d808ed3873bfd82d95ae7654f755c615486cfff8bbbc7b130",
    "tools/chromium-1254/chrome-mac-arm64/Google Chrome for Testing.app": "c367e670323674472f08bee319b0347d4c5babe56496d7bfc50fa98408a21d62",
}


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def tree(p):
    h = hashlib.sha256()
    for f in sorted(p.rglob("*")):
        if f.is_symlink():
            sp.need(f.resolve(strict=True).is_relative_to(p), "Linked runtime dependency moved.")
            continue
        if f.is_file() and f.name != ".DS_Store":
            h.update(f.relative_to(p).as_posix().encode() + b"\0" + bytes.fromhex(digest(f)))
    return h.hexdigest()


def browser_tools():
    home = next((p for p in Path(sys.executable).parents if p.name == ".hermes"), None)
    sp.need(home, "The local browser harness is unavailable.")
    tools = []
    for name, want in BROWSER.items():
        path = (home / name).resolve(strict=True)
        sp.need(
            path.is_relative_to(home) and (tree(path) if path.is_dir() else digest(path)) == want,
            "The browser or driver version changed. No page was launched.",
        )
        tools.append(path)
    node, driver, app = tools
    return [node, HERE / "web_checks.cjs", driver, app / "Contents/MacOS/Google Chrome for Testing"]


def child(cmd, raw, seconds, env):
    p = subprocess.run(
        cmd, cwd=env["HOME"], input=sp.encode(raw), capture_output=True, env=env, timeout=seconds
    )
    sp.need(p.returncode == 0 and len(p.stdout) < 400000, "The isolated adapter could not finish.")
    return json.loads(p.stdout)


def typescript(code, env):
    if len(code.encode()) > 512 * 1024 or re.search(r"(?m)^\s*(?:import\b|export\s+(?:\*|\{))", code):
        return {"gap": "Choose a small, standalone TypeScript module."}
    path, stamp = sp.available(["example.ts"])["esbuild"]
    p = Path(path)
    sp.need(p.resolve(strict=True) == p and list(sp.identity(p.stat())) == stamp, "The transpiler changed.")
    # stdin transform only. No project directory, build, plugins or import resolution.
    out = subprocess.run(
        [path, "--loader=ts", "--target=es2020", "--log-level=error", "--log-limit=1"],
        input=code.encode(),
        env=env,
        cwd=env["HOME"],
        timeout=5,
        capture_output=True,
    )
    sp.need(list(sp.identity(p.stat())) == stamp, "The transpiler changed during the transform.")
    if out.returncode:
        if out.returncode == 1 and b"<stdin>:" in out.stderr:
            return {"defect": "The TypeScript source did not parse."}
        return {"gap": "The isolated TypeScript transform failed."}
    return out.stdout.decode()


def typecheck(source, signatures, env):
    # No install, checkout search, module resolution or config discovery.
    # Validate the immutable compiler and its declaration files before use.
    try:
        if len(source.encode())>512*1024:return {"gap":"TypeScript source exceeds the standalone size budget."}
        home=next(p for p in Path(sys.executable).parents if p.name==".hermes")
        node=home/"tools/node-26.15.1-darwin-arm64/bin/node"
        lib=home/"hermes-agent/node_modules/.pnpm/typescript@6.0.3/node_modules/typescript/lib"
        js=lib/"typescript.js"
        sp.need(node.resolve(strict=True)==node and digest(node)==BROWSER[str(node.relative_to(home))],
                "The TypeScript runtime changed.")
        sp.need(js.resolve(strict=True)==js and digest(js)=="569177652966bd528c319171c7dd22860dbf72bde116cbc4f644f1d02bb12e39",
                "The compiler changed.")
        h=hashlib.sha256()
        for p in sorted(lib.glob("lib.*.d.ts")):
            sp.need(p.resolve(strict=True)==p,"Linked compiler definition.")
            h.update(p.name.encode()+b"\0"+bytes.fromhex(digest(p)))
        sp.need(h.hexdigest()=="4cbe89cfed059c9b2671826b442c3eeacc70e48fd776f67932402155346266e9",
                "The compiler definitions changed.")
        check=child([node,"--permission","--allow-fs-read="+str(lib),"--max-old-space-size=192","--no-addons",
                     HERE/"type_checks.cjs",js],dict(source=source,signatures=signatures),12,env)
        sp.need(type(check) is dict and (check=={"ok":True} or set(check) in ({"gap"},{"defect"})),"Unexpected response.")
        return check
    except Exception:
        return {"gap":"The pinned TypeScript compiler or its controls were unavailable."}


def functions(items, env, *, integer_ids=()):
    out = {}
    compiled = {}
    for i, kind, code, name, args in items:
        try:
            exact = kind=="js" and i in integer_ids
            if kind == "ts":
                if code not in compiled:
                    compiled[code] = typescript(code, env)
                code = compiled[code]
                if type(code) is dict:
                    out[i] = code
                    continue
                kind = "js"
            raw = dict(kind=kind, code=code, name=name, args=args)
            if exact:raw["integer_return"]=True
            row = child([sys.executable, "-IBS", HERE / "cell.py"], raw, 4, env)
            sp.need(
                isinstance(row, dict) and set(row) in ({"value"}, {"gap"}, {"defect"}), "Bad function response."
            )
        except Exception:
            row = {"gap": "The isolated call could not finish within its limits."}
        out[i] = row
    return out


def normalize(row, value):
    if row["kind"] == "web" and "excludeText" in row:
        return {"value":bool(value.strip()) and value.strip().casefold()!=row["excludeText"].strip().casefold()}
    if row["kind"] == "web" and row["check"][0] == "contains":
        return {"value": row["expect"] in value}
    return {"value": value}


def read_data(row, files):
    # The input map contains only the frozen files needed for these tests.
    name = row["file"]
    if name == "@selection":
        flags = row["readable"]
        if len(flags) != row["count"]:
            return {"gap": "The selected inventory changed."}
        return {"value": all(flags)}
    if name == "@targets":
        if not row.get("batch"):
            return {"gap": "No JSON targets were approved."}
        mismatch = None
        for n in row["batch"]:
            result = read_data({**row, "file": n}, files)
            if result.get("gap"):
                return result
            if sp.encode(result) != sp.encode({"value": row["expect"]}) and mismatch is None:
                mismatch = {"defect": "Unexpected field in " + sp.short(n, 130) + " · " + preview(result)}
        return mismatch or {"value": row["expect"]}
    if name not in files:
        return {"gap": "The selected source was unavailable or exceeded the test budget."}
    code = files[name]
    if row["kind"] == "text":
        text = code
        mode = row["op"]
        if mode == "lacks" and not text.removeprefix("\ufeff").strip():
            return {"gap": "There is no document content to inspect for the excluded text."}
        if mode == "heading":
            lines = re.findall(r"^ {0,3}#{1,6}[ \t]+(.+?)\s*$", text, re.M)
            return {"value": row["needle"] in [line.strip() for line in lines]}
        if mode == "nonempty":
            return {"value": bool(text.strip())}
        if mode == "captured":
            return {"value": "\x00" not in text}
        found = row["needle"] in text
        return {"value": found if mode == "has" else not found}
    code = code.removeprefix("\ufeff")
    if row["kind"] == "table":
        try:
            reader = csv.reader(
                io.StringIO(code, newline=""),
                delimiter="\t" if name.lower().endswith(".tsv") else ",",
                strict=True,
            )
            heads = next(reader, [])
            if row.get("op") == "records" and len(heads) > 80:
                return {"gap": "The complete table exceeds the observation budget."}
            if not heads or len(heads) != len(set(heads)):
                return {"gap": "Expected a table with unique column headers."}
            if row.get("op") == "records":
                # Header and cells are parsed values. Quoting and newline style
                # are immaterial, but the order and number of records are not.
                records = [heads]
                size = 2 + len(sp.encode(heads))
                if size > 50000:
                    return {"gap": "The complete table exceeds the observation budget."}
                for fields in reader:
                    if len(fields) != len(heads):
                        return {"gap": "Ambiguous table width in this example."}
                    size += len(sp.encode(fields)) + 1
                    if len(records) >= 80 or size > 50000:
                        return {"gap": "The complete table exceeds the observation budget."}
                    records.append(fields)
                return {"value": records}
            if row["column"] not in heads:
                return {"defect": "The named table column is missing."}
            col = heads.index(row["column"])
            for index, fields in enumerate(reader):
                if len(fields) != len(heads):
                    return {"gap": "Ambiguous table width in this example."}
                if index == row["row"]:
                    return {"value": fields[col]}
            return {"defect": "The specified data row is missing."}
        except csv.Error:
            return {"gap": "This file needs a different table reader."}
    try:
        if row["kind"] == "toml":
            val = tomllib.loads(code)
        elif row["kind"] == "lines":
            val = [sp.parse_json(line) for line in code.splitlines() if line.strip()]
        else:
            val = sp.parse_json(code)
    except (ValueError, TypeError, OverflowError, RecursionError):
        return {
            "defect": "The data file did not parse as "
            + {"lines": "JSON lines", "toml": "TOML"}.get(row["kind"], "strict JSON")
            + "."
        }
    try:
        val = sp.pointer_value(val, row["pointer"])
    except (KeyError, IndexError):
        return {"defect": "The required field is missing."}
    try:
        if len(sp.encode(val)) > 50000:
            return {"gap": "The selected data value needs a narrower pointer."}
    except (TypeError, ValueError, OverflowError, RecursionError):
        return {"gap": "Select an ordinary JSON-compatible data value."}
    return {"value": val}


def collect(kind, tests, files, tools, env):
    if kind == "structure":
        result = {}
        for i, flag in [("valid", True), ("fault", False)]:
            sample = dict(inspect={"op": "imports"})
            result[i] = source_rules.measure(sample, source_rules.fixture(sample, flag))
        for row in tests:
            result[row["id"]] = source_rules.observe(row, files.get(row["file"]))
        return result
    if kind == "web":
        # Never supply expected values or test descriptions to the page.
        entries = [dict(id="valid", control="good"), dict(id="fault", control="bad")]
        webfiles = {}
        missing = {}
        for row in tests:
            if row["file"] not in files:
                continue
            # An empty source yields a synthetic empty DOM. A zero count there gives
            # no evidence about how a real page initializes, even on the baseline.
            if not files[row["file"]].removeprefix("\ufeff").strip():
                missing[row["id"]] = {"gap": "The page source is empty. There is no interface to exercise."}
                continue
            for path in row["assets"]:
                if path in files:
                    webfiles[path] = files[path]
            entries.append(
                dict(
                    id=row["id"], file=row["file"], steps=row["steps"], check=row["check"], paths=row["assets"]
                )
            )
        response = child(tools, dict(tests=entries, files=webfiles), min(35, 10 + 4 * len(entries)), env)
        sp.need([r["id"] for r in response] == [r["id"] for r in entries], "Unexpected browser observations.")
        return {**missing, **{r["id"]: {k: v for k, v in r.items() if k != "id"} for r in response}}
    if kind in ("py", "js", "ts"):
        examples = []
        for name, factor in (("valid", 2), ("fault", 3)):
            snippet = (
                ("def twice(x):\n    return x*" + str(factor))
                if kind == "py"
                else "function twice(x){return x*" + str(factor) + ";}"
            )
            if kind == "ts":
                snippet = "export " + snippet.replace("(x)", "(x: number): number")
            examples.append((name, kind, snippet, "twice", [7]))
        signatures=defaultdict(dict)
        if kind=="ts":
            for row in tests:
                if row.get("signature") and row["file"] in files:
                    signatures[row["file"]][row["call"]]=row["signature"]
        opinions={n:typecheck(files[n],list(s.values()),env) for n,s in signatures.items()}
        held={}
        for row in tests:
            name=row["file"]
            if name in opinions and opinions[name]!={"ok":True}:
                held[row["id"]]=opinions[name]
            elif name in files:
                examples.append((row["id"], kind, files[name], row["call"], row["args"]))
        integer_ids={row["id"] for row in tests if kind=="js" and row.get("integer_return") is True}
        if integer_ids:
            # Keep the JSON controls too. Both normal trials and generated
            # procedures must distinguish a primitive BigInt from a wrong one.
            for key,delta in (("integer-valid",0),("integer-fault",1)):
                integer_ids.add(key)
                examples.append((key,"js","function twice(x){return BigInt(x)*2n+"+str(delta)+"n;}","twice",[7]))
        results=functions(examples,env,integer_ids=integer_ids)
        if integer_ids:
            for key,expected in (("integer-valid",14),("integer-fault",15)):
                sp.need(sp.encode(results.pop(key))==sp.encode({"value":expected}),"Exact integer control failed.")
        return {**results,**held}
    if kind == "json":
        probe = dict(kind=kind, file="test", pointer="/rows/0/label")
        good, bad = '{"rows":[{"label":"Quartz"}]}', '{"rows":[{"label":"Wrong"}]}'
        if any(t.get("pointer")=="" for t in tests):
            whole = dict(probe, pointer="")
            for raw, value in [('{"n":[1]}', {"n":[1]}), ('{"n":[1],"x":true}', {"n":[1],"x":True})]:
                sp.need(sp.encode(read_data(whole, {"test":raw})) == sp.encode({"value":value}),
                        "Whole JSON control failed.")
    elif kind == "toml":
        probe = dict(kind=kind, file="test", pointer="/item/label")
        good, bad = '[item]\nlabel = "Quartz"', '[item]\nlabel = "Wrong"'
    elif kind == "lines":
        probe = dict(kind=kind, file="test", pointer="/1/label")
        good, bad = '{}\n{"label":"Quartz"}', '{}\n{"label":"Wrong"}'
    elif kind == "table":
        probe = dict(kind=kind, file="test", row=0, column="label")
        good, bad = 'name,label\n"one, two",Quartz', 'name,label\n"one, two",Wrong'
        if any(t.get("op") == "records" for t in tests):
            whole = dict(kind=kind, file="test.csv", op="records")
            expected = [["name","label"],["one, two","Quartz"]]
            for raw, value in [(good, expected), (good+"\nthree,Other", [*expected,["three","Other"]])]:
                sp.need(read_data(whole, {"test.csv":raw}) == {"value":value}, "Whole CSV control failed.")
    else:
        probe = dict(kind=kind, file="test", op="has", needle="Quartz")
        good, bad = "Read Quartz", "Read Qwerty"
    result = {i: read_data(probe, {"test": body}) for i, body in (("valid", good), ("fault", bad))}
    for row in tests:
        result[row["id"]] = read_data(row, files)
    return result


def claim(ev, key, rows, wrong, suite, manifest):
    return ev.Claim(
        dict(
            format="riptide-claim/1",
            feature=key,
            version=1,
            behavior="Measure only the declared examples in this frozen project snapshot.",
            requirement=dict(
                id="private-examples",
                text="Compare each input with its frozen expected observation.",
                authority="Owner brief and independent test design. Supplemental examples only.",
                references=["suite-" + suite],
            ),
            domain=dict(
                input="object", output="object", limits="Finite examples. No approval for other behavior."
            ),
            examples=rows,
            faults=wrong,
            standards=[],
            sources=["snapshot-" + manifest],
            exclusions=["No general correctness or release decision."],
        )
    )


def preview(value):
    return sp.short(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")), 300)


def verify(req):
    ev, gate = sp.load_engine(Path(req["kit"]))
    grouped = defaultdict(list)
    for row in req["cases"]:
        grouped[row["kind"]].append(row)
    results = []
    controls = []
    for kind, tests in grouped.items():

        def record(r, status, reason, **extra):
            return dict(id=r["id"], status=status, reason=reason, **extra)

        try:
            tools = browser_tools() if kind == "web" else None
            rounds = []
            for _ in range(2):
                with tempfile.TemporaryDirectory(prefix="test-") as d:
                    env = dict(HOME=d, TMPDIR=d, PATH="/usr/bin:/bin", LANG="en_US.UTF-8", LC_ALL="en_US.UTF-8")
                    identity = secrets.token_hex(16)
                    samples = collect(kind, tests, req["files"], tools, env)
                    rounds.append((identity, samples))
            sp.need(rounds[0][0] != rounds[1][0], "Replay identity repeated.")
            good, bad = (
                (14, 21)
                if kind in ("py", "js", "ts")
                else (True, False)
                if kind in ("text", "structure")
                else ("Quartz", "Wrong")
            )
            baseline = claim(
                ev,
                "control-" + kind,
                [dict(id="control", input={"adapter": kind}, expected={"value": good})],
                {"control": {"value": bad}},
                req["suite"],
                req["manifest"],
            )

            def evaluate(which):
                left, right = [{"control": values[which]} for _, values in rounds]
                return ev.compare(baseline, left, right)

            positive, negative = evaluate("valid"), evaluate("fault")
            proof = gate.calibrate(baseline, positive, negative)
            controls.append(
                dict(
                    kind=kind,
                    outcome=proof["outcome"],
                    attempts=[dict(id=i, digest=ev.digest(x)) for i, x in rounds],
                )
            )
        except Exception:
            controls.append(dict(kind=kind, outcome="INCONCLUSIVE"))
            reason = {
                "web": "The pinned offline browser, driver or its control page was unavailable.",
                "py": "The isolated Python runtime or its controls were unavailable.",
                "structure": "The Python source checker or one of its controls was unavailable.",
                "js": "The isolated QuickJS runtime or its controls were unavailable.",
                "ts": "The pinned TypeScript transform, isolated JavaScript runtime or controls were unavailable.",
            }.get(kind, "The data checks could not be calibrated.")
            results.extend(record(r, "INCONCLUSIVE", reason) for r in tests)
            continue
        for row in tests:
            key = row["id"]
            pair = [run.get(key, {"gap": "The test input was unavailable or too large."}) for _, run in rounds]
            if not ev.same(*pair):
                results.append(record(row, "INCONCLUSIVE", "The two observations differed."))
                continue
            observed = pair[0]
            if observed.get("gap"):
                results.append(record(row, "INCONCLUSIVE", sp.short(observed["gap"])))
                continue
            if "value" not in observed and "defect" not in observed:
                results.append(record(row, "INCONCLUSIVE", "No typed observation."))
                continue
            evidence = {}
            if kind == "web":
                loaded = observed.get("loaded", [])
                if not loaded or row["file"] not in loaded or not set(loaded).issubset(row["assets"]):
                    results.append(
                        record(row, "INCONCLUSIVE", "No reliable record of the files the page loaded.")
                    )
                    continue
                relevant = set(loaded).intersection(row.get("focus", []))
                ordered_paths = sorted(
                    loaded, key=lambda name: (name not in relevant, name != row["file"], name)
                )
                evidence["loaded"] = dict(
                    count=len(loaded),
                    paths=ordered_paths[:6],
                    digest=ev.digest(loaded),
                    targets=len(relevant) if "focus" in row else None,
                )
                if "focus" in row and not relevant:
                    results.append(
                        record(
                            row,
                            "INCONCLUSIVE",
                            "The page did not load any of the web files in the edit. "
                            "Choose a page that uses the change.",
                            observed=preview(observed.get("value")),
                            **evidence,
                        )
                    )
                    continue
            expected = True if kind == "web" and row["check"][0] == "contains" else row["expect"]
            # Keep the full typed value in the comparison. Summaries in the panel are bounded.
            item = {"id": key, "input": {"contract": ev.digest(row)}, "expected": {"value": expected}}
            subject = claim(
                ev, "example-" + kind, [item], {key: {"missing": True}}, req["suite"], req["manifest"]
            )
            vals = [{key: (normalize(row, x["value"]) if "value" in x else x)} for x in pair]
            test = ev.compare(subject, *vals)
            status = test["outcome"]
            reason = observed.get("defect") or (
                "Matched on both reads." if status == "TESTED" else "The same mismatch appeared twice."
            )
            if kind == "structure":
                reason = source_rules.LABELS[row["inspect"]["op"]] + (
                    " · matched on both source reads." if status=="TESTED" else " · the same contradiction appeared twice.")
            results.append(
                record(
                    row,
                    status,
                    reason,
                    observed=preview(observed.get("value", observed.get("defect"))),
                    observation_sha256=ev.digest(observed),
                    **evidence,
                )
            )
    ordered = {r["id"]: r for r in results}
    sp.need(len(ordered) == len(req["cases"]), "Missing test result.")
    return dict(checks=[ordered[r["id"]] for r in req["cases"]], controls=controls)


if __name__ == "__main__":
    try:
        payload = json.loads(sys.stdin.buffer.read())
        out = verify(payload)
        sys.stdout.buffer.write(sp.encode(out))
    except Exception:
        sys.exit(2)
