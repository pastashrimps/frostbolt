"""Run core regressions with a throwaway installation, no downloads or project approvals."""

import argparse
import os
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", help="Run only the disposable CSV exercise.")
    parser.add_argument(
        "--repair", action="store_true", help="Include the sample repair and retest."
    )
    options = parser.parse_args()
    if options.repair and not options.demo:
        parser.error("--repair requires --demo")
    with tempfile.TemporaryDirectory(prefix="frostbolt-check-") as directory:
        home = Path(directory).resolve()
        base = home / ".codex"
        ice = base / "iceblock"
        env = {
            "HOME": str(home),
            "PATH": str(home / ".local/bin") + os.pathsep + os.environ["PATH"],
            "TMPDIR": str(home),
            "GIT_CONFIG_NOSYSTEM": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }

        def run(*args, cwd=ROOT):
            if not options.demo:
                print("Checking", *args, flush=True)
            subprocess.run(
                [sys.executable, *args],
                cwd=cwd,
                env=env,
                check=True,
                timeout=300,
                stdout=subprocess.DEVNULL if options.demo else None,
            )

        if not options.demo:
            run("-IB", "install.py", "--check")
            run("-IB", "tests/test_distribution.py")
        run("-IB", "install.py", "--apply")
        venv.EnvBuilder(with_pip=False).create(ice / ".venv")
        if options.demo:
            command = [home / ".local/bin/frostbolt", "demo"]
            if options.repair:
                command.append("--repair")
            return subprocess.run(command, cwd=home, env=env, check=False, timeout=180).returncode
        run("-IB", "frostbolt/tests/test_workflow.py", cwd=base)
        run("-IB", "frostbolt/tests/test_supervision.py", cwd=base)
        run("-IB", "frostbolt/tests/test_boundaries.py", cwd=base)
        run("-IB", "frostbolt/tests/test_continuity.py", cwd=base)
        run("-IB", "frostbolt/tests/test_controls.py", cwd=base)
        run("-IB", "frostbolt/tests/test_iceblock.py", cwd=base)
        run("-B", "-m", "unittest", "discover", "-s", "checks", cwd=ice)
        run("-IB", "examples/dispatch/test_dispatch.py", cwd=ice)
        run("-IB", "adapters/xcode/test_adapter.py", cwd=ice)
    print("Core checks passed. Optional external toolchains and live agents are outside this run.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Check stopped. {error}") from None
