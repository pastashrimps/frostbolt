"""Rehearse one review with real local checks and simulated worker and owner turns."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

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

        def call(*command):
            result = subprocess.run(
                [cli, "--root", root, *command],
                cwd=root,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=60,
            )
            require(result.returncode == 0, "Sample handoff failed. Check the installed files.")
            return json.loads(result.stdout)

        task = call(
            "begin", "--via", "chat", "--goal", "Read a single CSV record.", "--feature", args[-1]
        )["id"]

        def assign(role, note, *flags, worker=None):
            claim = call("claim", task)
            require(claim.get("assignment", {}).get("role") == role, f"Sample paused before {role}.")
            if role == "repair":
                name, fixed = fixtures.script(fixtures.CATALOG["columns"], "alternative")
                require(name == "calculate.py", "Unexpected sample file.")
                (root / name).write_text(fixed, encoding="utf-8")
                flags = ("--changes", name)
            if role == "review":
                report, code = fixtures.execute(ice, "review", *args, "--json", codes=(0, 1, 2))
                require(code != 2, "Iceblock could not complete the sample. Check the installation.")
                flags = ("--run", report["run"], "--seal", report["seal_sha256"])
            return call(
                "finish",
                task,
                claim["ticket"],
                "--worker",
                "demo-" + (worker or role),
                "--note",
                note,
                *flags,
            )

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

        assign("catchup", "Read RULE.md for the single-record CSV requirement.")
        assign("research", "Preserve empty fields, spaces, quoted commas and escaped quotes.")
        gate = assign("design", "Challenge a naive split using a comma inside a quoted field.")
        print("Design review · a comma inside quotes belongs to the field.")
        call("decide", task, gate["gate"], "approve", "--note", "Approve this training case only.")
        assign("build", "Use the bundled faulty parser.", "--changes", "calculate.py")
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
            print("Stopped before repair. To repeat with one example fix, run frostbolt demo --repair")
            return 1

        call("decide", task, first["gate"], "repair", "--note", "One sample fix and one fresh retest.")
        assign("repair", "Preserve quoted fields.")
        print("One sample repair · fresh review of the same rule")
        second = review("retest")["result"]
        require(
            second["outcome"] == "TESTED" and result["run"] != second["run"],
            "The retest did not produce a fresh passing result.",
        )
        print("Only these CSV examples passed. No proof or release approval.")
        return 0
