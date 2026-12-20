"""Public interface. There is no argument for a verdict or a shell command."""

import argparse
import json
import subprocess
from pathlib import Path

from engine.evidence import exit_code, slug
from engine.gate import ERRORS, reason
from engine.registry import canonical
from . import procedure, display, metrics
from .review import review
from .scope import explore


def parser():
    p = argparse.ArgumentParser(
        prog="iceblock", allow_abbrev=False, description="Local, evidence-backed feature reviews."
    )
    commands = p.add_subparsers(dest="command", required=True)
    metrics.configure(
        commands.add_parser(
            "metrics",
            allow_abbrev=False,
            help="Score a scoped history, regression or independent trial ledger",
        )
    )
    bench = commands.add_parser(
        "bench", allow_abbrev=False, help="Run the frozen cross-project regression cases"
    )
    bench.add_argument("--json", action="store_true", help="Include all per-case scores")
    for name, help_text in [
        ("scope", "List just feature IDs, or inspect one approved scope"),
        ("review", "Collect new native and calibrated evidence for one feature"),
        ("evidence", "Audit a single saved record by run ID and seal"),
        ("draft", "Create a private, inactive native test procedure"),
        ("inspect", "Review the exact inputs and fingerprint without running tests"),
        ("pin", "Record an explicit, versioned procedure approval"),
    ]:
        run = commands.add_parser(name, allow_abbrev=False, help=help_text)
        run.add_argument("root", type=Path)
        run.add_argument("--feature", required=name != "scope")
        if name == "scope":
            run.add_argument("--guide", action="store_true")
            run.add_argument("--json", action="store_true", help="Scope always returns JSON")
        if name in ("review", "evidence"):
            detail = run
            detail.add_argument(
                "--json", action="store_true", help="Bounded summary with the first witness"
            )
            detail.add_argument(
                "--full", action="store_true", help="Expand private records, logs and observations"
            )
        if name == "evidence":
            run.add_argument("--run", required=True)
            run.add_argument("--seal", required=True)
        if name == "pin":
            run.add_argument("--fingerprint", required=True)
            run.add_argument("--reviewer", required=True)
    return p


def main():
    args = parser().parse_args()
    adjudicate = args.command in ("review", "evidence")
    try:
        if args.command == "metrics":
            result = metrics.calculate(args)
            print(
                json.dumps(result, sort_keys=True, separators=(",", ":"))
                if args.json
                else metrics.brief(result)
            )
            return 0
        if args.command == "bench":
            from benchmarks.quality import runner

            result = runner.run()
            if args.json:
                print(json.dumps(result, sort_keys=True, separators=(",", ":")))
            else:
                print(
                    f"{result['outcome']}  {result['exact']}/{result['runs']} runs | "
                    f"{result['cases']} paired cases | {result['pair_changes']} paired changes | "
                    f"{result['exposed']} leaks"
                )
                print("Run", result["run"])
                print("Seal", result["seal_sha256"])
            return exit_code(result["outcome"])
        root, feature = canonical(args.root), slug(args.feature) if args.feature is not None else None
        if args.command == "review":
            raw = review(root, feature)
            result = display.retrieve(root, feature, raw["run"], raw["seal_sha256"], full=args.full)
        elif args.command == "evidence":
            result = display.retrieve(root, feature, args.run, args.seal, full=args.full)
        elif args.command == "scope":
            result = explore(root, feature, args.guide)
        elif args.command == "pin":
            result = procedure.pin(root, feature, args.fingerprint, args.reviewer)
        else:
            result = {"inspect": procedure.inspect, "draft": procedure.draft}[args.command](
                root, feature
            )
        status = (
            exit_code(result["outcome"])
            if adjudicate or (args.command == "scope" and "outcome" in result)
            else 0
        )
    except (*ERRORS, subprocess.SubprocessError, RecursionError, AttributeError, IndexError) as exc:
        result = dict(outcome="INCONCLUSIVE", complete=False, reason=reason(exc))
        status = 2
    if adjudicate and not (args.json or args.full):
        print(display.brief(result))
    else:
        print(
            json.dumps(
                result, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            )
        )
    return status
