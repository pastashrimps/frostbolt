"""Repeatable CLI regression. Raw runs are captured before any comparison to labels."""
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from engine.drivers import child_env, runtime_path
from engine.evidence import digest, encode, exit_code, parse, require, same
from engine.history import audit, persist, start
from engine.registry import KIT, fingerprint, read, safe, utc, write
from workflow.judge import derive
from workflow.native import counts
from workflow.procedure import code_files
from .fixtures import execute, fixture, script
from .labels import schedule
from .programs import CATALOG

ROOT = Path(__file__).resolve().parent
PIN = "a2ed7ff1d511a0b1343492d8a0c70320ed429c1287d70b45e459e4662f17cf5f"
INPUTS = ["Protocol.md", "programs.py", "fixtures.py", "labels.py", "__init__.py"]
FOLDER = "quality"


def frozen():
    plan = parse(read(ROOT, "design.json"))
    require(digest(plan) == PIN and same(plan["cases"], schedule()) and
            same(plan["hashes"], fingerprint(ROOT, INPUTS)), "Regression protocol or labels changed.")
    return plan["cases"]


def environment():
    return digest(fingerprint(KIT, code_files() + ["benchmarks/quality/runner.py"]))


def direct(base, root, cfg, mode):
    name, _ = script(cfg, mode)
    node = shutil.which("node", path=runtime_path())
    require(node, "Regression needs local Node.")
    command = [node] if cfg["language"] == "node" else [KIT/".venv/bin/python","-IB"]
    values = [x for x, _ in cfg["examples"]]
    env = child_env(base)
    actual = subprocess.run([*command,root/name], input=encode(values), capture_output=True, cwd=root,
                            check=True, env=env, timeout=10)
    smoke = subprocess.run([KIT/".venv/bin/python","-IB",root/"TESTS.py"], capture_output=True,
                           cwd=root, stdin=subprocess.DEVNULL, env=env, timeout=20)
    return dict(outputs=parse(actual.stdout), native_exit=smoke.returncode,
                stdout=smoke.stdout.decode(), stderr=smoke.stderr.decode())


def trial(entry):
    project, mode = entry["project"], entry["mode"]
    with tempfile.TemporaryDirectory(dir=safe(KIT,"scratch",directory=True), prefix="matrix-") as tmp:
        base = Path(tmp)
        root, cli, args = fixture(base/"trial", project, mode, conflict=entry["conflict"])
        reference = direct(base,root,CATALOG[project],mode)
        scope, scope_status = execute(cli,"scope",*args,codes=(0,2))
        summary, status = execute(cli,"review",*args,"--json",codes=(0,1,2))
        detail, cached_status = execute(cli,"evidence",*args,"--run",summary["run"],"--seal",
                                        summary["seal_sha256"],"--full",codes=(0,1,2))
        require(status == cached_status and all(same(detail[k],v) for k,v in summary.items()),
                "CLI and saved evidence disagree.")
        return dict(trial=entry["trial"], direct=reference, scope=scope, scope_exit=scope_status,
                    summary=summary, detail=detail, exit=status)


def file_hash(data):
    return sha256(data).hexdigest()


def check_archive(record):
    detail = record["detail"]
    row = dict(detail["review"])
    expected = row.pop("seal_sha256")
    logs = detail["native_logs"]
    seal = {"report.json": file_hash(encode(row)+b"\n")}
    for name, value in logs.items():
        if value:
            seal["native."+name] = file_hash(value.encode())
    require(digest(seal) == expected == detail["seal_sha256"] == record["summary"]["seal_sha256"],
            "Trial evidence or native output changed.")
    if row["native"]["outcome"] == "TESTED":
        totals = counts(row["suite"],logs["stdout"].encode(),logs["stderr"].encode())
        require(all(same(row["native"][k],v) for k,v in totals.items()), "Bad native counts.")
    child = detail["checker"]
    if child is not None:
        sha = digest({"report.json": file_hash(encode(child)+b"\n")})
        require(row["check"]["seal_sha256"] == sha and child["project"] == row["project"] and
                child["feature"] == row["feature"] and same(child["identity"],row["identity"]) and
                child["receipt"] == row["check"]["receipt"], "Checker record mismatch.")
        if child["outcome"] in ("TESTED","VIOLATION"):
            subject,_ = derive(child)
            require(same(row["witnesses"],subject["witnesses"]), "Witness drift.")
    require(all(same(record["summary"][k],row[k]) for k in
            ("receipt","run","feature","project","outcome","controls","complete","coverage")),
            "Summary disagrees with the sealed record.")
    require(not row["complete"] or child is not None, "Successful trial is missing child evidence.")
    return row


def assess(entry, record):
    require(record["trial"] == entry["trial"], "Out-of-order trial.")
    d = record["direct"]
    require(same(d["outputs"],entry["public"]) and type(d["native_exit"]) is int and d["native_exit"] in entry["baseline_exit"],
            "Public program or native baseline disagrees with independent labels.")
    if entry["mode"]=="empty-suite":
        require(re.search(r"^Ran 0 tests in [0-9.]+s\n+\s*(?:NO TESTS RAN|OK)\s*\Z", d["stderr"], re.M),
                "Missing explicit zero-test baseline.")
    row = check_archive(record)
    expected, status = entry["status"], row["outcome"]
    leaks = b"COPIED_ABSINTHE" in encode([record["scope"],record["detail"]])
    coverage = row["coverage"]
    observed = entry["observed"]
    actual = {w["id"]:w["observed"] for w in row["witnesses"]}
    paired = dict(outcome=status, complete=row["complete"], controls=row["controls"],
                  native=row["native"]["outcome"], coverage=coverage, differences=actual)
    exact = (status == expected and same(row["complete"],entry["complete"]) and
             row["native"]["outcome"] == entry["native"] and row["controls"] == entry["controls"] and
             same(row["witnesses"],entry["witnesses"]) and same(coverage["observed"],observed) and
             same(coverage["replays"],2 if observed else 0) and
             coverage["required"] == (0 if entry["mode"] in ("native-only","stale") else 5) and
             record["exit"] == exit_code(status) and not leaks and
             record["scope_exit"] == (2 if entry["mode"]=="stale" else 0))
    return dict(trial=entry["trial"], project=entry["project"], mode=entry["mode"],
                conflict=entry["conflict"], expected=expected, actual=status,
                complete=row["complete"], correct=bool(exact), exposed=leaks, signature=digest(paired),
                native_exit=d["native_exit"], witnesses=len(row["witnesses"]))


def score(folder):
    rows, unique, ids = [], set(), set()
    for entry in frozen():
        record = parse(read(folder,entry["trial"]+".json",4194304))
        result = assess(entry,record)
        item = record["detail"]["review"]
        require(item["project"] not in unique, "Reused a checkout.")
        unique.add(item["project"])
        for run in (record["detail"]["checker"] or {}).get("attempts",{}).values():
            for attempt in run.get("attempts",[]):
                require(attempt["id"] not in ids, "Reused attempt.")
                ids.add(attempt["id"])
        rows.append(result)
    paired = sum(a["signature"] != b["signature"] for a,b in zip(rows[::2],rows[1::2],strict=True))
    correct = sum(r["correct"] for r in rows)
    return dict(rows=rows, runs=len(rows), cases=len(rows)//2, exact=correct,
                pair_changes=paired, exposed=sum(r["exposed"] for r in rows),
                outcome="TESTED" if correct==len(rows) and not paired else "VIOLATION")


def run():
    design, code = frozen(), environment()
    folder = start(KIT,FOLDER,PIN)
    for entry in design:
        write(folder/(entry["trial"]+".json"),trial(entry))
    results = score(folder)
    require(environment()==code,"Verifier changed during regression.")
    result = dict(format="iceblock-regression/1", utc=utc(), design=PIN, engine=code,
                  run=folder.name, **results)
    persist(folder,result)
    return replay(folder.name,result["seal_sha256"])


def replay(run_id, expected):
    require(re.fullmatch(r"[0-9]{8}T[0-9]{6}\.[0-9]{6}Z-[0-9a-f]{10}",run_id),
            "Invalid regression run ID.")
    folder = safe(KIT,f"runs/{FOLDER}/{PIN}/{run_id}",directory=True)
    report,seal = audit(folder)
    require(expected == seal and report["design"] == PIN and report["run"] == run_id and
            report["format"]=="iceblock-regression/1", "Regression seal or protocol changed.")
    results = score(folder)
    require(all(same(report[k],v) for k,v in results.items()), "Recomputed regression differs.")
    return dict(report,seal_sha256=seal, current_engine=report["engine"]==environment())
