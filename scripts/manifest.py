"""Build SOURCE.sha256 from explicitly staged Git objects, never untracked workspace files."""

import argparse
import re
import struct
import subprocess
from hashlib import sha256
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "SOURCE.sha256"
TOP = {
    ".gitignore",
    ".gitattributes",
    "AGENTS.md",
    "README.md",
    "CONTRIBUTING.md",
    "install.py",
    "THIRD_PARTY_NOTICES.md",
}
FOLDERS = {".github", "docs", "examples", "frostbolt", "iceblock", "scripts", "skills", "tests"}
FORMATS = {".py", ".md", ".mmd", ".json", ".txt", ".swift", ".cjs", ".yaml"}
EXECUTABLES = {"frostbolt/bin/frostbolt", "iceblock/bin/iceblock", "iceblock/verify-kit"}
# Only the panel and the synthetic library demo need web source formats.
WEB_SOURCES = {
    "hermes/src/plugin.jsx",
    "hermes/src/style.css",
    "hermes/guide/practice-library/index.html",
    "hermes/guide/practice-library/styles.css",
    *(f"hermes/guide/practice-library/src/{name}.js" for name in ("app", "books", "library", "render")),
}
# Artwork stays in the documentation. Only these paths, dimensions and byte budgets are allowed.
ARTWORK = {
    "docs/images/frostbolt.png": (1536, 512, 190_000),
    "docs/images/quoted-comma.png": (1440, 504, 30_000),
    "docs/images/hermes/run-map.png": (1220, 900, 150_000),
    "docs/images/hermes/start.png": (1000, 1020, 95_000),
    "docs/images/hermes/steer.png": (420, 797, 65_000),
    "docs/images/hermes/evidence.png": (760, 803, 110_000),
    "docs/images/hermes/proofs.png": (732, 684, 75_000),
}


def check_artwork(name, contents):
    width, height, budget = ARTWORK[name]
    header = b"\x89PNG\r\n\x1a\n\0\0\0\x0dIHDR" + struct.pack(">II", width, height)
    if (
        len(contents) > budget
        or not contents.startswith(header)
        or not contents.endswith(b"\0\0\0\0IEND\xae\x42\x60\x82")
    ):
        raise SystemExit(f"Expected a {width} x {height} PNG of at most {budget} bytes: {name}")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def listed_sources():
    ignored = git("ls-files", "--cached", "--ignored", "--exclude-standard", "-z")
    if ignored:
        raise SystemExit(
            "Private or generated paths were staged. Check git ls-files -ci --exclude-standard."
        )
    result = {}
    for entry in git("ls-files", "--stage", "-z").split(b"\0"):
        if not entry:
            continue
        meta, name = entry.decode("utf-8").split("\t", 1)
        mode, oid, stage = meta.split(" ")
        if name == MANIFEST.name:
            continue
        path = PurePosixPath(name)
        role = (
            name in TOP or name in WEB_SOURCES or name in EXECUTABLES or name in ARTWORK
            or (path.parts[0] in FOLDERS and path.suffix in FORMATS)
            or (path.parts[0] == "hermes" and path.suffix in {".py", ".cjs", ".yaml", ".json", ".md", ".txt"})
        )
        expected_mode = "100755" if name in EXECUTABLES else "100644"
        if (
            not role
            or mode != expected_mode
            or stage != "0"
            or not re.fullmatch(r"[A-Za-z0-9_.\-/]+", name)
        ):
            raise SystemExit(
                "Review this path, index stage or executable bit before distribution: " + name
            )
        contents = git("cat-file", "blob", oid)
        if name in ARTWORK:
            check_artwork(name, contents)
        elif len(contents) > 256 * 1024 or b"\0" in contents:
            raise SystemExit("Unexpected binary or oversized source: " + name)
        else:
            contents.decode("utf-8")
        result[name] = sha256(contents).hexdigest()
    if not (TOP | EXECUTABLES | WEB_SOURCES | ARTWORK.keys()) <= result.keys():
        raise SystemExit("Stage the complete source tree first.")
    return "".join(f"{result[name]}  {name}\n" for name in sorted(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Refresh only the working copy of SOURCE.sha256."
    )
    args = parser.parse_args()
    content = listed_sources()
    if MANIFEST.is_symlink() or (MANIFEST.exists() and MANIFEST.stat().st_nlink != 1):
        raise SystemExit("Refusing a linked manifest.")
    if args.write:
        MANIFEST.write_text(content, encoding="utf-8")
        print("Refreshed SOURCE.sha256 from the index. Review and stage the manifest.")
    elif MANIFEST.read_text(encoding="utf-8") != content:
        raise SystemExit(
            "The manifest differs from the staged content. Run scripts/manifest.py --write after review."
        )
    else:
        print("The manifest matches all other files in the index.")


if __name__ == "__main__":
    main()
