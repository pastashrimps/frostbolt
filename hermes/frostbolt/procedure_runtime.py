"""Offline test adapter, copied into the immutable Iceblock profile.

Native checks exercise loadability and interface health on their own. The driver
returns observations, never verdicts. Calibration uses deliberately distinct data
fixtures through the same parsers, isolated functions and browser, never the app.
"""
from collections import defaultdict
import csv
from hashlib import sha256
import html
import io
import json
from pathlib import Path
import sys
import tempfile
import tomllib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import trial_runner as runner
from source_probe import encode, need


def fixture_page(row, value):
    what = row["check"][0]
    # Build an inert control. No page-supplied markup or script enters it.
    text = html.escape(str(value), quote=True)
    # Blank text is a legitimate result after a reset. An empty inline
    # span collapses, which fails the visibility check in the control itself.
    # Reserve a visible box only in the synthetic fixture. The real subject
    # and the browser's visibility requirement stay unchanged.
    body = '<span class="probe" style="display:inline-block;min-width:1em;min-height:1em">' + text + '</span>'
    if what == "count":
        need(type(value) is int and 0 <= value <= 1000, "Unbounded control.")
        body = '<span class="probe">x</span>' * value
    elif what == "value":
        body = '<input class="probe" value="' + text + '">'
    elif what == "visible":
        body = '<div class="probe"' + ('' if value else ' hidden') + '>x</div>'
    elif what in ("checked", "disabled", "focused"):
        attr = "autofocus" if what == "focused" else what
        body = '<input class="probe" type="checkbox"' + (' ' + attr if value else '') + '>'
    elif what == "fits":
        body = '<div class="probe" style="width:' + ("12" if value else "4100") + 'px">x</div>'
    page = "<!doctype html><title>Control</title><body>" + body + "</body>"
    return page, [what, ".probe"]


def control(row, value):
    """Construct a small executable substitute at the observed interface."""
    kind, key = row["kind"], row["id"]
    name = key + ".dat"
    data = dict(id=key, kind=kind, file=name)
    if kind == "structure":
        data.update(inspect=row["inspect"])
        return data, runner.source_rules.fixture(row,value)
    if kind == "web":
        name = key + ".html"
        if row["check"][0]=="rowTexts":
            need(isinstance(value,list) and len(value)<=12 and all(isinstance(x,str) for x in value),
                 "Expected a small list of row values.")
            data.update(file=name,assets=[name],steps=[],check=["rowTexts","ul li"])
            rows="".join("<li>"+html.escape(x)+"</li>" for x in value)
            return data,"<!doctype html><title>Probe</title><body><ul>"+rows+"</ul>"
        if row["check"][0]=="populated":
            data.update(file=name,assets=[name],steps=[],check=["populated","ul li"])
            return data, '<!doctype html><title>Probe</title><body><ul><li'+('' if value else ' hidden')+'>one</li></ul>'
        if row["check"][0]=="restoredOrder":
            data.update(file=name,assets=[name],steps=[["reload"]],check=["restoredOrder","ul li"])
            content="<!doctype html><title>Probe</title><body><ul><li>C</li><li>A</li><li>B</li></ul>"
            if not value:
                content+=("<script>const u=document.querySelector('ul');"
                    "if(sessionStorage.seen)u.prepend(u.lastElementChild);sessionStorage.seen=1;</script>")
            return data,content
        if row["check"][0]=="classic":
            asset=key+".js"
            data.update(file=name,assets=[name,asset],steps=[],check=["classic",asset])
            tag='<script '+('' if value else 'type="module" ')+'src="'+asset+'"></script>'
            return data, '<!doctype html><title>Probe</title><body>'+tag
        if row["check"][0]=="labeled":
            data.update(file=name,assets=[name],steps=[],check=["labeled","#field"])
            label='<label for="field">Count</label>' if value else ''
            return data,'<!doctype html><title>Probe</title><body>'+label+'<input id="field" placeholder="Count">'
        if row["check"][0]=="loaded":
            asset=key+".js"
            data.update(file=name,assets=[name,asset],steps=[],check=["loaded",asset])
            return data, '<!doctype html><title>Probe</title><body>' + ('<script src="'+asset+'"></script>' if value else '')
        page, check = fixture_page(row, value)
        data.update(file=name, assets=[name], steps=[], check=check)
        return data, page
    if kind in ("js", "ts", "py"):
        code = {
            "py": "def read_sample(x):\n    return x\n",
            "js": "function read_sample(x){return x;}",
            "ts": "function read_sample(x: unknown){return x;}",
        }[kind]
        data.update(call="read_sample", args=[value])
        return data, code
    if kind == "text":
        data.update(op="has", needle="glacier")
        return data, "glacier" if value else "snow"
    if kind == "table":
        if row.get("op")=="records":
            data.update(op="records",file=key+".csv")
            out=io.StringIO()
            csv.writer(out).writerows(value)
            return data,out.getvalue()
        data.update(column="name", row=0)
        out = io.StringIO()
        csv.writer(out).writerows([["name"], [value]])
        return data, out.getvalue()
    if kind=="json" and row.get("pointer")=="":
        data.update(pointer="")
        return data,json.dumps(value,allow_nan=False)
    data.update(pointer="/0/item" if kind == "lines" else "/item")
    if kind == "toml":
        return data, "item = " + toml_literal(value)
    return data, json.dumps({"item": value}, allow_nan=False)


def toml_literal(v):
    if type(v) is dict:
        return "{" + ",".join(toml_literal(k)+"="+toml_literal(x) for k,x in v.items()) + "}"
    if type(v) is list:
        return "[" + ",".join(map(toml_literal,v)) + "]"
    need(v is not None, "Null is not a TOML literal.")
    return json.dumps(v, ensure_ascii=False, allow_nan=False)


def files_for(recipe):
    root = Path(recipe["root"])
    result = {}
    total = 0
    for name in recipe["sources"]:
        path = root / name
        need(path.is_relative_to(root) and path.resolve(strict=True) == path and path.is_file()
             and path.stat().st_nlink == 1 and path.stat().st_size <= 4194304, "Unexpected subject.")
        body = path.read_bytes()
        total += len(body)
        need(total <= 32 * 1024**2 and b"\0" not in body, "Observation budget exceeded.")
        result[name] = body.decode("utf-8")
    return result


def table_shape(name, code):
    rows = csv.reader(io.StringIO(code, newline=""), delimiter="\t" if name.lower().endswith(".tsv") else ",", strict=True)
    head = next(rows)
    return bool(head and len(head) == len(set(head)) and all(len(r) == len(head) for r in rows))


def native_data(case, files):
    name = case["file"]
    body = files[name].removeprefix("\ufeff")
    if not body.strip():
        return False
    kind = case["kind"]
    if kind == "table":
        return table_shape(name, body)
    if kind == "toml":
        tomllib.loads(body)
    if kind in ("json","lines"):
        def unique(pairs):
            need(len(dict(pairs)) == len(pairs), "Duplicate data key.")
            return dict(pairs)
        for item in body.splitlines() if kind == "lines" else [body]:
            if item.strip():
                encode(json.loads(item, object_pairs_hook=unique))
    return True


def exercise(recipe, mode, env):
    controls = mode in ("reference", "regression")
    native = mode == "native"
    files = {} if controls else files_for(recipe)
    grouped = defaultdict(list)
    samples = {}
    if controls:
        samples = json.loads((HERE / "fixtures.json").read_bytes())[mode]
    for case in recipe["cases"]:
        c = dict(case)
        if c["kind"]=="statement":
            grouped["statement"].append(c)
            continue
        if controls:
            c, body = control(c, samples[c["id"]])
            files[c["file"]] = body
            if c.get("check",[""])[0] in ("loaded","classic"):
                files[c["check"][1]] = "void 0;"
        elif c["kind"] == "web":
            c["assets"] = [n for n in files if n == c["file"] or n.lower().endswith((".js",".mjs",".cjs",".css"))]
            if native:
                # Separate mobile/desktop journey. Ignore behavioral predictions.
                # A test only counts if it starts, reaches its controls and renders.
                c.update(steps=[["viewport", 390, 844], *[s for s in c["steps"] if s[0] != "viewport"]],
                         check=["fits" if recipe["responsive"] else "visible", "body"])
        grouped[c["kind"]].append(c)
    out = {}
    loaded = set()
    for kind, rows in grouped.items():
        if kind=="statement":
            import provers
            for c in rows:
                header=c["header"]
                if controls:
                    header="theorem calibration : (2 : Nat) = "+("2" if mode=="reference" else "3")
                    body="import Std\n"+header+" := by rfl\n"
                else:
                    body=files[c["file"]]
                proof=provers.standalone(body,None,env,None if native else header)
                need(proof.get("status") in {"VERIFIED","VIOLATION"},"The theorem check was inconclusive.")
                good=proof["status"]=="VERIFIED"
                out[c["id"]]=good if native else {"value":good}
            continue
        if native and kind not in ("py", "js", "ts", "web", "structure"):
            for case in rows:
                out[case["id"]] = native_data(case, files)
            continue
        tools = runner.browser_tools() if kind == "web" else None
        results = runner.collect(kind, rows, files, tools, env)
        good, bad = ((14,21) if kind in ("py","js","ts") else (True,False) if kind in ("text","structure") else ("Quartz","Wrong"))
        need(encode(results["valid"]) == encode({"value":good}) and
             encode(results["fault"]) == encode({"value":bad}), "Adapter control failed.")
        for row in rows:
            key = row["id"]
            value = results[key]
            need("gap" not in value and ("value" in value or "defect" in value), "No stable observation.")
            if kind == "web":
                paths = value.get("loaded", [])
                need(row["file"] in paths and set(paths).issubset(row["assets"]), "Unobserved page.")
                loaded.update(paths)
            if native and kind == "structure":
                # The source must parse completely under the pinned interpreter
                # and each injected positive and negative control must calibrate.
                # The driver compares the boolean property independently.
                runner.source_rules.module(files[row["file"]])
                out[key] = type(value.get("value")) is bool
            elif native:
                # For functions check the public signature really accepts these
                # inputs and produces serializable data, independently of its value.
                out[key] = "value" in value and (kind != "web" or value["value"] is True)
            elif "defect" in value:
                out[key] = {"defect": value["defect"]}
            else:
                out[key] = {"value": value["value"]}
    if not controls and recipe["webTargets"]:
        need(set(recipe["webTargets"]).issubset(loaded), "A required web asset was not exercised.")
    return out


def main():
    mode, seal = sys.argv[1:]
    raw = (HERE / "recipe.json").read_bytes()
    need(sha256(raw).hexdigest() == seal, "Changed recipe.")
    recipe = json.loads(raw)
    native = mode == "native"
    rows = recipe["cases"]
    if not native:
        request = json.load(sys.stdin)
        need(encode(request["probes"]) == encode([dict(id=r["id"],input={k:v for k,v in r.items() if k!="id"})
               for r in rows]), "Unreviewed probe.")
    with tempfile.TemporaryDirectory(prefix="iceblock-") as d:
        env = dict(HOME=d, TMPDIR=d, PATH="/usr/bin:/bin", LANG="en_US.UTF-8", LC_ALL="en_US.UTF-8")
        result = exercise(recipe, mode, env)
    if native:
        passed = sum(result[r["id"]] is True for r in rows)
        reply = dict(passed=passed, failed=len(rows)-passed, skipped=0)
    else:
        observations = []
        for row in rows:
            value = result[row["id"]]
            if "excludeText" in row and "value" in value:
                value = runner.normalize(row,value["value"])
            if "containsText" in row and "value" in value:
                value = {"value": row["containsText"] in value["value"]}
            need(len(encode(value)) <= 8000, "Oversized observation.")
            observations.append(dict(id=row["id"], value=value))
        reply = dict(run=request["run"], observations=observations)
    sys.stdout.buffer.write(encode(reply))


if __name__ == "__main__":
    main()
