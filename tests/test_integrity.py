import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from integrity import compare_trees, inventory
from vault import initialize

ROOT = Path(__file__).resolve().parents[1]


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source = self.base / "source"
        self.copy = self.base / "copy"
        initialize(self.source)

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", ROOT / "vault.py", *args],
                                capture_output=True, text=True, cwd=self.base)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def populate(self):
        fixtures = ROOT / "tests/fixtures"
        for item in fixtures.glob("*/*"):
            target = self.source / item.relative_to(fixtures)
            target.write_bytes(item.read_bytes())
            target.chmod(0o600)
        shutil.copytree(self.source, self.copy)

    def test_complete_copy_cli(self):
        self.populate()
        self.cli("validate", self.copy, "--private", "--baseline", self.source)
        self.cli("compare", self.source, self.copy)
        task = self.copy / "tasks/sample.md"
        task.write_text(task.read_text().replace("status: open", "status: done"))
        self.cli("validate", self.copy, "--baseline", self.source)
        self.cli("compare", self.source, self.copy, code=1)

    def test_matching_invalid_trees_fail_cli(self):
        (self.source / "tasks/bad.md").write_bytes(b"invalid")
        shutil.copytree(self.source, self.copy)
        self.cli("compare", self.source, self.copy, code=1)

    def test_different_paths(self):
        self.populate()
        extra = self.copy / "assets/extra"
        extra.touch()
        with self.assertRaisesRegex(ValueError, "extra"):
            compare_trees(self.source, self.copy)
        extra.unlink()
        (self.copy / "areas").rmdir()
        with self.assertRaisesRegex(ValueError, "missing"):
            compare_trees(self.source, self.copy)

    def test_mode_changes(self):
        self.populate()
        page = self.copy / "index.md"
        page.chmod(0o400)
        with self.assertRaisesRegex(ValueError, "mode mismatch"):
            compare_trees(self.source, self.copy)
        inventory(self.copy, private=True)
        for mode in (0o640, 0o604, 0o4600, 0o000):
            page.chmod(mode)
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                inventory(self.copy, private=True)

    def test_different_owner(self):
        with patch("integrity.os.geteuid", return_value=self.source.stat().st_uid + 1):
            with self.assertRaisesRegex(ValueError, "owner"):
                inventory(self.source, private=True)

    def test_nested_and_identical_roots(self):
        for other in (self.source, self.source / "tasks", self.base):
            with self.assertRaises(ValueError):
                compare_trees(self.source, other)

    def test_unreferenced_asset_and_navigation(self):
        (self.source / "assets/raw.bin").write_bytes(b"\x00\xff")
        shutil.copytree(self.source, self.copy)
        for name in ("assets/raw.bin", "AGENTS.md", "index.md"):
            (self.copy / name).write_bytes(b"changed")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "content"):
                compare_trees(self.source, self.copy)
            shutil.copyfile(self.source / name, self.copy / name)

    def test_reject_special_entries(self):
        path = self.source / "assets/untrusted"
        os.mkfifo(path)
        with self.assertRaises(ValueError):
            inventory(self.source)
        path.unlink()
        path.symlink_to(self.base)
        with self.assertRaises(ValueError):
            inventory(self.source)

    def test_failed_second_write_rolls_back_only_new_entries(self):
        existing = self.base / "existing"
        existing.write_text("preserve")
        real_open = os.open

        def fail_second(path, flags, mode):
            if len(list(self.copy.glob("*.md"))) == 1:
                raise OSError("simulated failure")
            return real_open(path, flags, mode)

        with patch("vault.os.open", side_effect=fail_second):
            with self.assertRaisesRegex(OSError, "simulated"):
                initialize(self.copy)
        self.assertFalse(self.copy.exists())
        self.assertEqual(existing.read_text(), "preserve")
        initialize(self.copy)

    def test_failed_postcheck_keeps_unrelated_file(self):
        def collision(root, **kwargs):
            (root / "unexpected").write_text("preserve")
            raise ValueError("simulated failure")

        with patch("vault.inventory", side_effect=collision):
            with self.assertRaises(OSError):
                initialize(self.copy)
        self.assertEqual((self.copy / "unexpected").read_text(), "preserve")
        self.assertEqual(len(list(self.copy.iterdir())), 1)

    def test_template_link_rejected_before_creation(self):
        (self.source / "index.md").unlink()
        (self.source / "index.md").symlink_to(self.source / "AGENTS.md")
        with patch("vault.TEMPLATE", self.source):
            with self.assertRaises(ValueError):
                initialize(self.copy)
        self.assertFalse(self.copy.exists())

    def test_cli_rehearsal_from_empty_directory(self):
        destination = self.base / "demo"
        self.cli("init", destination)
        self.cli("validate", destination, "--private")
        for item in (ROOT / "tests/fixtures").glob("*/*"):
            target = destination / item.parent.name / item.name
            target.write_bytes(item.read_bytes())
            target.chmod(0o600)
        shutil.copytree(destination, self.copy)
        self.cli("compare", destination, self.copy)
        self.cli("validate", self.copy, "--private", "--baseline", destination)
        (self.copy / "inbox/sample.md").unlink()
        self.cli("compare", destination, self.copy, code=1)
        self.cli("validate", self.copy, "--baseline", destination, code=1)
        self.cli("validate", destination, "--private")

    def test_local_diagnostics_escape_paths_and_hide_values(self):
        self.populate()
        task = self.source / "tasks/sample.md"
        renamed = task.rename(self.source / "tasks/private\nname.md")
        renamed.write_text("---\ntitle: SECRET_TEST\ntitle: again\n---\n")
        default = self.cli("validate", self.source, code=1)
        detail = self.cli("validate", self.source, "--show-paths", code=1)
        self.assertNotIn("private", default.stderr)
        self.assertIn(r"tasks/private\nname.md", detail.stderr)
        for result in (default, detail):
            self.assertIn("duplicate key on line 3", result.stderr)
            self.assertNotIn("SECRET_TEST", result.stderr)
            self.assertEqual(len(result.stderr.splitlines()), 1)

    def test_reference_diagnostics(self):
        self.populate()
        task = self.source / "tasks/sample.md"
        task.write_text(task.read_text().replace("sample-inbox", "private-id"))
        result = self.cli("validate", self.source, "--show-paths", code=1)
        self.assertIn("tasks/sample.md", result.stderr)
        self.assertIn("invalid source", result.stderr)
        self.assertNotIn("private-id", result.stderr)

    def test_both_duplicate_locations_in_stable_order(self):
        self.populate()
        task = self.source / "tasks/sample.md"
        shutil.copyfile(task, self.source / "tasks/another.md")
        result = self.cli("validate", self.source, "--show-paths", code=1)
        self.assertIn("'tasks/sample.md': duplicate ID (first seen in 'tasks/another.md')",
                      result.stderr)
        self.assertNotIn("sample-task", result.stderr)

    def test_private_baseline_filename_hidden_by_default(self):
        self.populate()
        path = self.copy / "tasks/sample.md"
        path.rename(self.copy / "tasks/private.md").write_text("---\nkey: [\n---\n")
        result = self.cli("validate", self.source, "--baseline", self.copy, code=1)
        self.assertIn("invalid baseline", result.stderr)
        self.assertIn("near line", result.stderr)
        self.assertNotIn("private.md", result.stderr)
