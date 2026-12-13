import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from retrieval import lookup, search, tasks
from qmd_adapter import resolve, stage
from vault import initialize

ROOT = Path(__file__).resolve().parents[1]


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "general"
        initialize(self.root)
        shutil.copytree(ROOT / "tests/fixtures", self.root, dirs_exist_ok=True)
        self.note = self.root / "knowledge/sample.md"

    def ids(self, query):
        return [hit["id"] for hit in search(self.root, query)]

    def test_canonical_citations(self):
        self.assertEqual(search(self.root, "blue box"), [
            {"id": "sample-knowledge", "type": "knowledge",
             "title": "Synthetic knowledge", "sources": ["sample-inbox"]}])
        self.assertEqual(self.ids("check label"), ["sample-task"])
        self.assertEqual(self.ids("example"), ["sample-knowledge"])
        self.assertCountEqual(self.ids("SYNTHETIC"), ["sample-knowledge", "sample-task"])

    def test_refresh_rebuild_and_archive(self):
        before = self.ids("blue")
        self.assertEqual(before, self.ids("blue"))
        self.note.write_text(self.note.read_text().replace("blue", "violet"))
        self.assertEqual(self.ids("blue"), [])
        self.assertEqual(self.ids("violet"), before)
        self.note.rename(self.root / "archive/renamed.md")
        self.assertEqual(self.ids("violet"), [])

    def test_scope(self):
        for path in (self.root.parent / "private.md", self.root / "assets/raw.md",
                     self.root / "index.md", self.root / "AGENTS.md", self.root / "inbox/sample.md"):
            with path.open("a") as stream:
                stream.write("excludedterm")
        self.assertEqual(self.ids("excludedterm"), [])
        self.assertEqual(self.ids("inbox"), [])

    def test_symlink_and_sensitivity_fail_closed(self):
        self.note.write_text(self.note.read_text().replace("general", "private"))
        with self.assertRaises(ValueError):
            search(self.root, "box")
        self.note.unlink()
        self.note.symlink_to(self.root.parent / "private.md")
        with self.assertRaises(ValueError):
            search(self.root, "box")

    def test_literal_query_and_limits(self):
        self.assertEqual(self.ids('blue OR "label"'), [])
        self.assertEqual(len(search(self.root, "box", 1)), 1)
        for query, limit in [("***", 1), ("a" * 257, 1), ("box", 21), ("box", 0)]:
            with self.assertRaises(ValueError):
                search(self.root, query, limit)

    def test_read_only_cli(self):
        def snapshot():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        before = snapshot()
        output = subprocess.check_output([sys.executable, "-B", ROOT / "retrieval.py",
                                          self.root, "blue"], cwd=self.root.parent)
        self.assertEqual(json.loads(output)[0]["id"], "sample-knowledge")
        self.assertEqual(before, snapshot())

    def test_lookup_uses_id_not_filename(self):
        self.note.rename(self.root / "knowledge/renamed.md")
        result = lookup(self.root, "sample-knowledge")
        self.assertEqual(result["body"].strip(), "The sample box is blue.")
        self.assertEqual(result["sources"], ["sample-inbox"])
        for invalid in ("../index.md", "/etc/passwd", "sample-inbox", "unknown"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                lookup(self.root, invalid)
        (self.root / "knowledge/renamed.md").rename(self.root / "archive/note.md")
        with self.assertRaises(ValueError):
            lookup(self.root, "sample-knowledge")

    def test_snippet_scope_and_bound(self):
        self.note.write_text(self.note.read_text() + "Z" * 500)
        hit = search(self.root, "blue", snippets=True)[0]
        self.assertIn("blue", hit["snippet"])
        self.assertNotIn("schema_version", hit["snippet"])
        self.assertLessEqual(len(hit["snippet"]), 320)
        self.assertNotIn("snippet", search(self.root, "blue")[0])

    def add_task(self, key, status, due=None):
        text = (self.root / "tasks/sample.md").read_text().replace("sample-task", key)
        text = text.replace("status: open", "status: " + status)
        if due:
            text = text.replace("status:", f"due_date: '{due}'\nstatus:")
        (self.root / "tasks" / (key + ".md")).write_text(text)

    def test_task_scope_and_order(self):
        self.add_task("beta", "in_progress", "2026-12-10")
        self.add_task("alpha", "open", "2026-12-10")
        self.add_task("later", "open", "2026-12-11")
        self.add_task("finished", "done", "2026-12-01")
        self.add_task("removed", "cancelled")
        self.assertEqual([r["id"] for r in tasks(self.root)],
                         ["alpha", "beta", "later", "sample-task"])
        self.assertEqual(len(tasks(self.root, "all")), 6)
        self.assertEqual(tasks(self.root, "done")[0]["id"], "finished")
        self.assertEqual([r["id"] for r in tasks(self.root, due_through="2026-12-10")],
                         ["alpha", "beta"])
        with self.assertRaises(ValueError):
            tasks(self.root, due_through="2026-02-30")
        (self.root / "tasks/alpha.md").rename(self.root / "archive/alpha.md")
        self.assertEqual(len(tasks(self.root)), 3)

    def test_tasks_exceed_search_cap(self):
        for n in range(25):
            self.add_task(f"test-{n}", "open")
        self.assertEqual(len(tasks(self.root)), 26)

    def test_adapter_ignores_untrusted_text_and_denies_stale_results(self):
        target = self.root.parent / "staged"
        stage(self.root, target)
        files = list(target.iterdir())
        self.assertEqual(len(files), 2)
        name = next(p.name for p in files if "blue" in p.read_text())
        hit = {"file": "qmd://general/" + name, "title": "false", "snippet": "false"}
        indexed = {"file": hit["file"] + "?index=fixture"}
        self.assertEqual(resolve(self.root, [indexed, hit]), search(self.root, "blue"))
        for suffix in ("?index=other", "?index=fixture&extra=1"):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                resolve(self.root, [{"file": hit["file"] + suffix}])
        self.note.write_text(self.note.read_text().replace("blue", "red"))
        for stale in (hit, indexed):
            with self.assertRaises(ValueError):
                resolve(self.root, [stale])

    def test_adapter_rejects_unexpected_results(self):
        for hits in (None, [{}], [{"file": "../outside"}], [{"file": "qmd://private/test.md"}],
                     [{"file": "qmd://general/../outside"}], [{}] * 21):
            with self.subTest(hits=hits), self.assertRaises(ValueError):
                resolve(self.root, hits)
        with self.assertRaises(ValueError):
            stage(self.root, self.root / "derived")

    def test_cli_modes(self):
        def run(*args):
            return subprocess.run([sys.executable, "-B", ROOT / "retrieval.py", self.root, *args],
                                  capture_output=True, text=True)
        self.assertIn("body", json.loads(run("--get", "sample-knowledge").stdout))
        self.assertEqual(json.loads(run("--tasks").stdout)[0]["status"], "open")
        self.assertIn("snippet", json.loads(run("blue", "--snippets").stdout)[0])
        for args in (("--tasks", "--limit", "1"), ("blue", "--status", "done"),
                     ("--tasks", "--get", "x")):
            self.assertEqual(run(*args).returncode, 2)
