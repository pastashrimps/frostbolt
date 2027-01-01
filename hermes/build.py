"""Assemble a pinned, installable Frostbolt for Hermes ZIP outside the checkout."""
import argparse
import csv
import io
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = "cde43d9048e927c4221a2be9e99eeee2e5b65dc2"  # Frostbolt v0.6.0
DATE = (2027, 1, 1, 0, 0, 0)
COMMANDS = {"Install": "install", "Check": "verify", "Uninstall": "remove"}
EXECUTABLES = {
    "frostbolt/engine/frostbolt/bin/frostbolt",
    "frostbolt/engine/iceblock/bin/iceblock",
    "frostbolt/engine/iceblock/verify-kit",
}
DOCUMENTS = ("README.md", "GUIDE.md", "Compatibility.md", "NOTICE.md")


def digest(data):
    return sha256(data).hexdigest()


def member(archive, name, data, mode):
    entry = zipfile.ZipInfo(name, DATE)
    entry.create_system = 3
    entry.external_attr = (0o100000 | mode) << 16
    archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def dependencies(lock, folder):
    """Keep Hypothesis as wheels. Reproduce the private pytest archive in RECORD order."""
    output = {}
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w") as archive:
        for name, expected, url in json.loads(lock):
            if not re.fullmatch(r"[\w.-]+\.whl", name) or not (
                url.startswith("https://files.pythonhosted.org/packages/") and url.endswith("/" + name)
            ):
                raise SystemExit("Unexpected wheel location.")
            if folder is None:
                with urllib.request.urlopen(url, timeout=45) as response:
                    data = response.read(8 * 1024 * 1024)
            else:
                data = (folder / name).read_bytes()
            if digest(data) != expected:
                raise SystemExit(f"Wheel checksum mismatch for {name}")
            if name.startswith(("hypothesis-", "sortedcontainers-")):
                output["wheels/" + name] = data
                continue
            with zipfile.ZipFile(io.BytesIO(data)) as wheel:
                record, = (n for n in wheel.namelist() if n.endswith(".dist-info/RECORD"))
                for path, *_ in csv.reader(wheel.read(record).decode().splitlines()):
                    member(archive, path, wheel.read(path), 0o600)
    output["qa-pytest.zip"] = bundle.getvalue()
    return output


def panel(folder, esbuild):
    if subprocess.check_output([esbuild, "--version"], text=True).strip() != "0.28.2":
        raise SystemExit("Build the panel with esbuild 0.28.2.")
    # v1.6.8 embedded one terminal blank line in the CSS text.
    with (folder / "src/style.css").open("ab") as file:
        file.write(b"\n")
    result = subprocess.check_output([
        esbuild, "src/plugin.jsx", "--bundle", "--format=esm", "--target=es2022",
        "--jsx=automatic", "--external:react", "--external:react/jsx-runtime",
        "--external:@hermes/plugin-sdk", "--loader:.css=text",
    ], cwd=folder)
    subprocess.run(["node", "--input-type=module", "--check"], input=result, check=True)
    return result


def runtime(sources, folder, args):
    expected = json.loads(sources["hermes/runtime.json"])["files"]
    files = dependencies(sources["hermes/wheels.json"], args.wheels)
    files["desktop/plugin.js"] = panel(folder, args.esbuild)
    for path, data in sources.items():
        if path.startswith("hermes/frostbolt/"):
            name = path.removeprefix("hermes/frostbolt/")
            # Preserve the released bytes without adding trailing blank lines to Git.
            if digest(data + b"\n") == expected.get(name):
                data += b"\n"
            files[name] = data
    for name in expected:
        if name.startswith("engine/"):
            obj = ENGINE + ":" + name.removeprefix("engine/")
            files[name] = subprocess.check_output(["git", "--no-replace-objects", "show", obj], cwd=ROOT)
    actual = {name: digest(data) for name, data in files.items()}
    if actual != expected:
        changed = sorted(k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k))
        raise SystemExit("Runtime does not match runtime.json: " + ", ".join(changed))
    return files


def assemble(sources, folder, args):
    for path, data in sources.items():
        if path.startswith(("hermes/src/", "hermes/guide/practice-library/", "hermes/tests/")):
            dest = folder / path.removeprefix("hermes/")
        elif path.startswith("docs/images/hermes/"):
            dest = folder / "guide" / Path(path).name
        else:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    for name in ("start.py", "manage.py", "check.py", "wheels.json"):
        (folder / name).write_bytes(sources["hermes/" + name])
    for name in DOCUMENTS:
        data = sources["hermes/" + name].replace(b"../docs/images/hermes/", b"guide/")
        data = data.replace(b"](../iceblock/", b"](frostbolt/engine/iceblock/")
        (folder / name).write_bytes(data)
    for label, command in COMMANDS.items():
        launcher = folder / f"{label} Frostbolt.command"
        launcher.write_text(f'#!/bin/zsh\nset -eu\ncd "$0:a:h"\nexec /usr/bin/python3 -IB start.py {command}\n')
    subprocess.run([sys.executable, "-IB", "src/guide.py"], cwd=folder, check=True)
    for name, data in runtime(sources, folder, args).items():
        dest = folder / "frostbolt" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    (folder / "package.json").write_bytes(sources["hermes/runtime.json"])
    runpy.run_path(str(folder / "manage.py"))["check_source"]()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New directory outside the repository")
    parser.add_argument("--esbuild", default=os.environ.get("ESBUILD", "esbuild"))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--wheels", type=Path, help="Directory with the seven pinned Python wheels")
    group.add_argument("--fetch", action="store_true", help="Fetch the pinned wheels from PyPI")
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists() or out.is_relative_to(ROOT):
        parser.error("Choose a new output directory outside the repository.")
    sources = runpy.run_path(str(ROOT / "install.py"))["source_files"]()
    version = json.loads(sources["hermes/frostbolt/dashboard/manifest.json"])["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("Unexpected plugin version.")
    with tempfile.TemporaryDirectory(prefix="frostbolt-build-") as temp:
        folder = Path(temp) / "Frostbolt-Hermes"
        assemble(sources, folder, args)
        out.mkdir(parents=True)
        archive = out / f"frostbolt-hermes-{version}.zip"
        with zipfile.ZipFile(archive, "x") as package:
            for file in sorted(folder.rglob("*")):
                if file.is_file():
                    name = file.relative_to(folder).as_posix()
                    mode = 0o755 if name in EXECUTABLES or name.endswith(".command") else 0o644
                    member(package, folder.name + "/" + name, file.read_bytes(), mode)
        checksum = f"{digest(archive.read_bytes())}  {archive.name}\n"
        (out / "SHA256SUMS").write_text(checksum)
        print(checksum, end="")


if __name__ == "__main__":
    main()
