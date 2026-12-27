"""Rehearse one review with real local checks and simulated worker and owner turns."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from checkout import require

STACK = Path(__file__).resolve().parents[2]


def stage(folder):
    """Copy only code. The real project registry and approvals never enter this exercise."""
    require(
        not any((parent / ".git").exists() for parent in folder.parents),
        "Choose a temporary directory outside a Git checkout for this exercise.",
    )
    source = STACK / "iceblock"
    python = source / ".venv/bin/python"
    require(python.is_file(), "Create Iceblock's Python environment first. See iceblock/SETUP.md.")
    kit = folder / "iceblock"
    for part in ("workflow", "engine", "bin", "benchmarks/quality"):
        shutil.copytree(source / part, kit / part, ignore=shutil.ignore_patterns("__pycache__"))
    for part in ("routing.py", "verify-kit", "benchmarks/__init__.py"):
        shutil.copy2(source / part, kit / part)
    (kit / ".venv").symlink_to(source / ".venv", target_is_directory=True)
    (kit / "scratch").mkdir(mode=0o700)
    # Import fixture code from the disposable copy so even its registry root is temporary.
    sys.path.insert(0, str(kit))
    from benchmarks.quality import fixtures

    require(fixtures.KIT == kit, "Could not isolate the sample registry.")
    root, ice, args = fixtures.fixture(kit / "scratch" / "csv", "columns", "changed")
    runner = folder / "worker"
    for part in ("bin", "lib"):
        shutil.copytree(STACK / "frostbolt" / part, runner / "frostbolt" / part)
    for guide in ("altertime", "tdd", "iceblock"):
        relative = Path("skills") / guide / "SKILL.md"
        (runner / relative).parent.mkdir(parents=True)
        shutil.copyfile(STACK / relative, runner / relative)
    (runner / "iceblock").symlink_to(ice.parents[1], target_is_directory=True)
    return root, runner / "frostbolt/bin/frostbolt", ice, args, fixtures


def run(repair):
    print("CSV practice · temporary files, simulated assignments and owner choices.")
    print("Frostbolt and Iceblock run locally. No live agents or project approvals.")
    with tempfile.TemporaryDirectory(prefix="frostbolt-demo-") as tmp:
        root, cli, ice, args, fixtures = stage(Path(tmp).resolve())

        auth = {}
        scratch = root.parent / "observations"
        scratch.mkdir()
        source = root / "calculate.py"
        faulty = source.read_bytes()
        source.write_text("print('[]')\n")
        sample = root.parent / "input"
        sample.write_text(json.dumps(['"a,b",c']))
        expected = root.parent / "expected"
        expected.write_text('[["a,b", "c"]]\n')
        change = "source/calculate.py"
        python = str(Path(sys.executable).resolve())

        def write(path, value):
            path.write_text(json.dumps(value))
            return str(path)

        selection = write(
            root.parent / "scope",
            {
                "package": None,
                "protected": [str(root / "RULE.md"), str(root / "TESTS.py")],
                "scratch": str(scratch),
                "forbidden": ["release"],
                "constraints": ["disposable practice only"],
                "changes": [change],
                "inputs": [str(sample)],
                "policy": "Compare the exact CSV output and reopen Iceblock",
                "exceptions": [],
            },
        )
        procedure = write(
            root.parent / "procedure",
            {"executable": python, "arguments": ["-IB", "@entry"], "stdin": str(sample)},
        )
        proposal = write(
            root.parent / "proposal",
            {
                "plan": str(root / "RULE.md"),
                "new_tests": {},
                "claims": [
                    {
                        "id": "columns",
                        "behavior": "Preserve quoted fields",
                        "feature": args[-1],
                        "positive": "Read a,b as two fields",
                        "negative": "A quoted comma cannot split a field",
                        "expectation": str(expected),
                        "alternative": None,
                    }
                ],
                "checks": [
                    {
                        "id": "comma",
                        "claim": "columns",
                        "category": "behavior",
                        "required": True,
                        "method": "external",
                        "procedure": procedure,
                        "target": change,
                        "dependencies": [],
                    }
                ],
            },
        )

        def call(*command):
            result = subprocess.run(
                [cli, "--root", root, *command],
                cwd=root,
                input=json.dumps(auth).encode(),
                capture_output=True,
                check=False,
                timeout=60,
            )
            require(
                result.returncode == 0, f"Sample {command[0]} failed. Check the installed files."
            )
            row = json.loads(result.stdout)
            if "gate" in row:
                auth.update(gate=row["gate"])
            return row

        state = call(
            "begin", "--via", "chat", "--goal", "Read a single CSV record.", "--scope", selection
        )
        task = state["id"]
        auth.update(state["auth"])

        def measure(job, stage):
            # This exercise runs only the bundled synthetic parser, never a user command.
            folder = scratch / (job + "-" + stage)
            folder.mkdir()
            script = folder / "entry"
            script.write_bytes(source.read_bytes())
            (folder / "in").write_bytes(sample.read_bytes())
            cmd = [python, "-IB", str(script)]
            p = subprocess.run(
                cmd,
                input=sample.read_bytes(),
                capture_output=True,
                check=False,
                timeout=10,
                cwd=folder,
            )
            (folder / "out").write_bytes(p.stdout)
            (folder / "err").write_bytes(p.stderr)
            capture = write(
                folder / "execution.json",
                {
                    "assignment": job,
                    "stage": stage,
                    "check": "comma",
                    "argv": cmd,
                    "cwd": str(folder),
                    "exit": p.returncode,
                    "loaded": [str(script)],
                    "stdout": str(folder / "out"),
                    "stderr": str(folder / "err"),
                },
            )
            return call("observe", task, "--check", "comma", "--stage", stage, "--record", capture)

        def assign(role, note, *flags, worker=None):
            claim = call("claim", task)
            require(
                claim.get("assignment", {}).get("role") == role, f"Sample paused before {role}."
            )
            auth.update(ticket=claim["ticket"])
            who, job = "demo-" + (worker or role), claim["job"]
            call("launch", task, "--state", "attached", "--worker", who)
            record = {"assignment": job, "skips": {}, "limits": []}
            if role in ("build", "repair"):
                require(measure(job, "baseline")["result"] == "fail", "Unexpected baseline.")
                if role == "build":
                    source.write_bytes(faulty)
                else:
                    name, fixed = fixtures.script(fixtures.CATALOG["columns"], "alternative")
                    require(name == source.name, "Unexpected sample file.")
                    source.write_text(fixed, encoding="utf-8")
                measure(job, "candidate")
                record.update(changes=[change], explanations={change: note})
            if role == "review":
                measure(job, "candidate")
                report, code = fixtures.execute(ice, "review", *args, "--json", codes=(0, 1, 2))
                require(
                    code != 2, "Iceblock could not complete the sample. Check the installation."
                )
                record.update(
                    receipts={"columns": {"run": report["run"], "seal": report["seal_sha256"]}},
                    specification={"summary": note, "violations": [], "suggestions": []},
                    standards={
                        "summary": "Checked the single sample change.",
                        "violations": [],
                        "suggestions": [],
                    },
                )
            if role in ("build", "repair", "review"):
                flags = ("--report", write(scratch / (job + ".json"), record))
            return call("finish", task, "--worker", who, "--note", note, *flags)

        def review(label):
            state = assign("review", "Check every example in the CSV rule.", worker=label)
            result = state["result"]
            require(
                state["phase"] == "decision" and result["complete"] and result.get("current"),
                "No current, complete sample result. Inspect the installation.",
            )
            print(f"Native tests · {result['native']['passed']} passed")
            coverage = result["coverage"]
            print(
                f"Independent check · {result['outcome']} · {coverage['observed']} examples, "
                f"{coverage['replays']} runs"
            )
            return state

        assign(
            "catchup", "Read RULE.md for the single-record CSV requirement.", "--fact", "RULE.md"
        )
        assign(
            "research",
            "Preserve empty fields, spaces, quoted commas and escaped quotes.",
            "--proposal",
            proposal,
        )
        assign(
            "design",
            "Challenge a naive split using a comma inside a quoted field.",
            "--counterexample",
            "Unconditional split",
        )
        print("Design review · a comma inside quotes belongs to the field.")
        call("decide", task, "approve", "--note", "Approve this training case only.")
        assign("build", "Use the bundled faulty parser.")
        first = review("reviewer")
        result = first["result"]
        require(
            result["outcome"] == "VIOLATION" and "repair" in first["choices"],
            "The sample failed to detect the planted error.",
        )
        evidence = result["witness"]
        print("Input    ", evidence["input"])
        for key in ("expected", "observed", "replay"):
            print(f"{key.capitalize():9}", json.dumps(evidence[key], ensure_ascii=False))
        if not repair:
            print(
                "Stopped before repair. To repeat with one example fix, run frostbolt demo --repair"
            )
            return 1

        call(
            "decide",
            task,
            "repair",
            "--claim",
            "columns",
            "--case",
            evidence["id"],
            "--note",
            "One sample fix and one fresh retest.",
        )
        assign("repair", "Preserve quoted fields.")
        print("One sample repair · fresh review of the same rule")
        second = review("retest")["result"]
        require(
            second["outcome"] == "TESTED" and result["run"] != second["run"],
            "The retest did not produce a fresh passing result.",
        )
        print("Only these CSV examples passed. No proof or release approval.")
        return 0
