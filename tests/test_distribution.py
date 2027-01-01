"""Black-box checks for ZIP installs, round-trip activation and disposable QA."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import venv
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
import install
from scripts import manifest


class Distribution(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Frostbolt trial ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / "Home"
        self.home.mkdir()
        self.commands = self.home / ".local/bin"
        self.kit = self.home / ".codex"
        self.discovery = self.home / ".agents/skills"
        self.env = {
            "HOME": str(self.home),
            "PATH": str(self.commands) + os.pathsep + os.environ["PATH"],
            "GIT_CONFIG_NOSYSTEM": "1",
            "TMPDIR": str(self.root),
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    def invoke(self, *args, status=0, cwd=None):
        result = subprocess.run(
            args,
            cwd=cwd or self.root,
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
            stdin=subprocess.DEVNULL,
            timeout=90,
        )
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result.stdout if status == 0 else result.stdout + result.stderr

    def installer(self, *args, status=0, src=SOURCE):
        return self.invoke(sys.executable, "-IB", src / "install.py", *args, status=status)

    def sample_source(self):
        dest = self.root / "Frostbolt source"
        for name in [*install.source_files(), "SOURCE.sha256"]:
            target = dest / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(SOURCE / name, target)
            target.chmod(0o600)  # Simulate an archive without executable bits.
        return dest

    def test_preview_is_read_only(self):
        self.assertIn("Verified", self.installer("--check"))
        self.assertIn("Preview only", self.installer())
        self.assertEqual(list(self.home.iterdir()), [])

    def test_installed_version_matches_release_without_creating_state(self):
        self.installer("--apply")
        version = self.invoke("frostbolt", "--version").strip()
        self.assertRegex(version, r"^Frostbolt \d+\.\d+\.\d+$")
        tag = "v" + version.split()[1]
        self.assertIn(f"[{version}]", (SOURCE / "README.md").read_text())
        self.assertIn(f"releases/tag/{tag})", (SOURCE / "docs/GETTING_STARTED.md").read_text())
        self.assertFalse(list((self.kit / "frostbolt").glob("*.sqlite*")))

    def test_zip_install_links_and_reinstall(self):
        source = self.sample_source()
        self.installer("--apply", src=source)
        for guide in install.GUIDES:
            link = self.discovery / guide
            self.assertTrue(link.is_symlink())
            self.assertEqual(link.resolve(), self.kit / "skills" / guide)
            self.assertIn(
                "allow_implicit_invocation: false", (link / "agents/openai.yaml").read_text()
            )
        for command in install.COMMANDS:
            self.assertIn("usage:", self.invoke(command, "--help"))
        for item in ("approvals", "profiles", "procedures", "evidence", "runs"):
            self.assertFalse((self.kit / "iceblock" / item).exists())
        self.assertFalse((self.kit / "frostbolt/projects.sqlite3").exists())
        self.assertFalse((self.kit / "frostbolt/supervised-v6.sqlite3").exists())
        self.assertFalse((self.kit / "docs/images").exists())
        self.assertFalse((self.kit / "hermes").exists())
        self.assertFalse((self.home / ".hermes").exists())
        conflicts = self.installer("--apply", src=source, status=1)
        expected = {self.kit / p for p in install.PARTS}
        expected.update(self.commands / c for c in install.COMMANDS)
        expected.update(self.discovery / s for s in install.GUIDES)
        self.assertEqual({Path(s) for s in conflicts.splitlines() if s.startswith("/")}, expected)
        self.assertIn("No changes made", conflicts)

    def test_existing_unrelated_skill_survives(self):
        self.discovery.mkdir(parents=True)
        other = self.discovery / "unrelated"
        other.write_text("keep")
        self.installer("--apply")
        self.assertEqual(other.read_text(), "keep")

    def test_dangling_link_conflict_stops_before_writes(self):
        self.discovery.mkdir(parents=True)
        (self.discovery / "tdd").symlink_to(self.home / "missing")
        self.assertIn("Existing destinations", self.installer("--apply", status=1))
        self.assertFalse(self.kit.exists())

    def test_linked_parent_rejected(self):
        (self.home / ".agents").symlink_to(self.root)
        self.assertIn("parent directory", self.installer("--apply", status=1))
        self.assertFalse(self.kit.exists())

    def test_partial_failure_rolls_back_our_files_only(self):
        self.discovery.mkdir(parents=True)
        with (
            patch.object(Path, "home", return_value=self.home),
            patch.object(Path, "symlink_to", side_effect=OSError("synthetic failure")),
        ):
            mask = os.umask(0o077)
            try:
                with self.assertRaisesRegex(OSError, "synthetic"):
                    install.install(install.source_files(), True)
            finally:
                os.umask(mask)
        self.assertFalse(self.kit.exists())
        self.assertTrue(self.discovery.is_dir())
        self.assertFalse(self.commands.exists())

    def test_readme_artwork_limits(self):
        for name, (_, _, budget) in manifest.ARTWORK.items():
            data = (SOURCE / name).read_bytes()
            manifest.check_artwork(name, data)
            wrong_width = data[:16] + bytes(4) + data[20:]
            oversized = data[:-12] + bytes(budget) + data[-12:]
            for sample in (b"not a PNG", wrong_width, data[:-1], oversized):
                with self.subTest(name=name, size=len(sample)), self.assertRaises(SystemExit):
                    manifest.check_artwork(name, sample)

    def test_broken_distribution_rejected(self):
        src = self.sample_source()
        manifest = src / "SOURCE.sha256"
        original = manifest.read_text()
        victim = src / "frostbolt/lib/demo.py"
        victim.write_text("tampered")
        self.assertIn("differs", self.installer("--check", src=src, status=1))
        manifest.write_text(
            "".join(row for row in original.splitlines(True) if "frostbolt/lib/demo.py" not in row)
        )
        self.assertIn("Incomplete", self.installer("--check", src=src, status=1))
        manifest.write_text(original + f"{sha256(b'x').hexdigest()}  ../outside\n")
        shutil.copyfile(SOURCE / "frostbolt/lib/demo.py", victim)
        self.assertIn("Unsafe relative", self.installer("--apply", src=src, status=1))
        self.assertFalse(self.kit.exists())

    def test_extra_unlisted_module_rejected(self):
        src = self.sample_source()
        (src / "iceblock/engine/extra.py").write_text("x = 0")
        self.assertIn("Unlisted source", self.installer("--apply", src=src, status=1))
        self.assertFalse(self.kit.exists())

    def test_existing_project_round_trip(self):
        self.installer("--apply")
        project = self.root / "Work tree"
        self.invoke("git", "init", "-q", str(project))
        file = project / "AGENTS.md"
        before = b"Existing instructions with no terminal newline"
        file.write_bytes(before)
        for action, enabled in [("status", False), ("on", True), ("status", True), ("off", False)]:
            result = json.loads(self.invoke("frostbolt", "project", action, cwd=project))
            self.assertIs(result["enabled"], enabled)
            self.assertEqual(result["project"], str(project))
        self.assertEqual(file.read_bytes(), before)
        self.assertEqual(json.loads(self.invoke("iceblock", "scope", str(project)))["features"], [])
        result = json.loads(
            self.invoke("iceblock", "scope", str(project), "--feature", "unknown", status=2)
        )
        self.assertEqual(result["outcome"], "UNTESTED")

    def test_demo_fails_closed_before_python_setup(self):
        self.installer("--apply")
        self.assertIn("Python environment", self.invoke("frostbolt", "demo", status=2))
        self.assertIn(
            "Omit --root", self.invoke("frostbolt", "--root", self.home, "demo", status=2)
        )

    def test_source_demo_preserves_current_home(self):
        marker = self.kit / "frostbolt/projects.sqlite3"
        marker.parent.mkdir(parents=True)
        marker.write_bytes(b"preserve this simulated install")
        before = set(self.home.rglob("*"))
        cli = [sys.executable, "-IB", SOURCE / "scripts/check.py"]
        self.assertIn("VIOLATION", self.invoke(*cli, "--demo", status=1))
        self.assertIn("TESTED", self.invoke(*cli, "--demo", "--repair"))
        self.assertIn("requires --demo", self.invoke(*cli, "--repair", status=2))
        self.assertEqual(before, set(self.home.rglob("*")))
        self.assertEqual(marker.read_bytes(), b"preserve this simulated install")

    def test_demo_both_paths_are_disposable(self):
        self.installer("--apply")
        venv.EnvBuilder(with_pip=False).create(self.kit / "iceblock/.venv")
        original = set(self.root.rglob("*"))
        stop = self.invoke("frostbolt", "demo", status=1)
        self.assertIn("Native tests · 2 passed", stop)
        self.assertIn("VIOLATION · 5 examples, 2 runs", stop)
        self.assertIn('Expected  ["a,b", "c"]', stop)
        self.assertIn('Replay    ["a", "b", "c"]', stop)
        self.assertNotIn("TESTED", stop)
        repaired = self.invoke("frostbolt", "demo", "--repair")
        self.assertLess(repaired.index("VIOLATION"), repaired.index("TESTED"))
        self.assertEqual(repaired.count("One sample repair"), 1)
        self.assertEqual(set(self.root.rglob("*")), original)

    def test_incomplete_supervisor_surface_rejected(self):
        src = self.sample_source()
        manifest = src / "SOURCE.sha256"
        victim = "frostbolt/lib/observations.py"
        manifest.write_text(
            "".join(row for row in manifest.read_text().splitlines(True) if victim not in row)
        )
        (src / victim).unlink()
        self.assertIn("Incomplete", self.installer("--check", src=src, status=1))
        self.assertFalse(self.kit.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
