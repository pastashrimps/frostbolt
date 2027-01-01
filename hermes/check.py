"""Run the offline Hermes package checks with the managed Hermes Python."""
import argparse
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parent
MODES = ("desktop", "cli", "project", "autopilot", "trusted", "many", "proof", "freight", "diagnostics")


def check(case):
    name, *args = case
    command = [sys.executable, "-IBu", f"tests/{name}.py", *args]
    label = " ".join(case)
    started = monotonic()
    try:
        result = subprocess.run(
            command, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=1500, stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        print(f"Timeout  {label}", flush=True)
        return False
    ok = result.returncode == 0 and "PASS" in result.stdout and "Traceback (most recent call last)" not in result.stdout
    detail = "" if ok else "\n" + result.stdout[-3000:]
    print(f"{'PASS' if ok else 'FAIL'}  {label} ({monotonic() - started:.1f}s){detail}", flush=True)
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--group", choices=("suite", "host", "all"), default="all")
    args = parser.parse_args()
    if not (ROOT / "package.json").is_file():
        parser.error("Run this from the unpacked release. See BUILD.md to assemble a local package.")
    cases = []
    if args.group != "host":
        cases.extend((p.stem,) for p in sorted((ROOT / "tests").glob("*.py")) if p.stem != "hermes")
    if args.group != "suite":
        cases.extend(("hermes",) if mode == "desktop" else ("hermes", "--" + mode) for mode in MODES)
    if not cases:
        parser.error("Missing release tests.")
    with ThreadPoolExecutor(args.jobs) as pool:
        outcomes = list(pool.map(check, cases))
    print(f"{sum(outcomes)}/{len(outcomes)} offline checks passed.")
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
