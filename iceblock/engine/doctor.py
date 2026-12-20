"""Check tool availability without importing a project profile."""

import subprocess
from pathlib import Path
from .drivers import browser_paths
from .registry import KIT, read
from .evidence import Gap, parse


def doctor():
    py = KIT / ".venv/bin/python"
    print("Iceblock 3 |", KIT)
    ok = True
    for name, cmd in (
        ("python", [py, "-IB", "-V"]),
        ("hypothesis", [py, "-IB", "-c", "import hypothesis;print(hypothesis.__version__)"]),
        ("z3 binding", [py, "-IB", "-c", "import z3; print(z3.get_version_string())"]),
        ("z3", ["z3", "-version"]),
        ("lean", ["lean", "--version"]),
        ("elan", ["elan", "--version"]),
        ("lake", ["lake", "--version"]),
        ("node", ["node", "--version"]),
    ):
        try:
            text = subprocess.check_output(
                cmd, cwd=KIT, stderr=subprocess.DEVNULL, timeout=15, text=True
            ).strip()
            print(name, text)
        except (subprocess.SubprocessError, OSError):
            print("INCONCLUSIVE", name, "unavailable")
            ok = False
    try:
        module, browser = browser_paths()
        print(
            "playwright",
            parse(read(Path(module).resolve(), "package.json"))["version"],
            Path(browser).parents[1].name,
        )
    except (OSError, Gap, KeyError):
        print("INCONCLUSIVE optional Chromium component driver unavailable")
    return 0 if ok else 2
