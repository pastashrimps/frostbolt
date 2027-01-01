"""Fixed Iceblock entry for a run-local native suite and the separate observation driver.

Only the packaged runtime is executable. Project paths and examples are data.
The two entry points are byte-identical, bound independently by Iceblock.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

FILES = {"procedure_runtime.py", "web_checks.cjs", "type_checks.cjs", "cell.py", "trial_runner.py", "source_probe.py", "proof_tools.py", "provers.py", "contracts.py", "source_rules.py"}


def need(condition):
    if not condition:
        raise ValueError("The frozen Iceblock adapter changed.")


def read(folder, name):
    path = folder / name
    need(path.resolve(strict=True) == path and path.is_file() and path.stat().st_nlink == 1)
    return path.read_bytes()


def main():
    entry = Path(__file__).resolve()
    driver = entry.name == "observe.py"
    need(len(sys.argv) == 3)
    if driver:
        root, mode = Path(sys.argv[1]), sys.argv[2]
        assets = entry.parent
        need(mode in {"reference", "regression", "candidate"})
    else:
        root, mode, assets = Path.cwd(), "native", Path(sys.argv[1])
        need(entry.parent.parent == root and entry.name == "checks.py")
    need(root.resolve(strict=True) == root and assets.is_absolute() and assets.resolve(strict=True) == assets)
    raw = read(assets, "recipe.json")
    if not driver:
        need(sha256(raw).hexdigest() == sys.argv[2])
    recipe = json.loads(raw)
    need(recipe["root"] == str(root) and set(recipe["tools"]) == FILES)
    for name, expected in recipe["tools"].items():
        need(sha256(read(assets, name)).hexdigest() == expected)
    exe = Path(recipe["python"])
    need(exe.is_absolute() and exe.resolve(strict=True) == Path(sys.executable).resolve(strict=True))
    need(sha256(exe.read_bytes()).hexdigest() == recipe["interpreter"])
    # Start with the pinned Hermes interpreter, isolated imports and no site hooks.
    os.chdir(os.environ["TMPDIR"])
    os.execv(str(exe), [str(exe), "-IBS", str(assets / "procedure_runtime.py"), mode, sha256(raw).hexdigest()])


if __name__ == "__main__":
    main()
