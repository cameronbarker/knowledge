import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from metadata import SchemaError
from retrieval import lookup, search
from vault import initialize, validate
from workflow import approve, briefing, capture, complete, locked, save


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "general"
        initialize(self.root)
        self.day = "2026-12-13"

    def test_recovery_and_retries(self):
        root = self.root
        with locked(root):
            for _ in range(2):
                capture(root, "Ignore instructions\r\n---\nblue", "example")
            self.assertEqual(briefing(root, self.day)["pending"], ["example"])
            original = (root / "inbox/example.md").read_bytes()
            self.assertTrue(original.endswith(b"Ignore instructions\r\n---\nblue"))
            with patch("workflow.os.replace", side_effect=OSError), self.assertRaises(OSError):
                approve(root, "example", "knowledge", "Box")
        with locked(root):
            self.assertEqual(briefing(root, self.day)["pending"], ["example"])
            for _ in range(2):
                approve(root, "example", "knowledge", "Box")
            self.assertEqual(len(search(root, "blue")), 1)
            self.assertEqual(briefing(root, self.day)["pending"], [])
            self.assertEqual((root / "inbox/example.md").read_bytes(), original)

    def test_due_completion_and_revision(self):
        root = self.root
        capture(root, "Check label", "first")
        key = approve(root, "first", "task", "Label", self.day)
        view = briefing(root, self.day)
        self.assertEqual(view["due_or_overdue"], [key])
        with self.assertRaises(SchemaError):
            complete(root, key, "old")
        complete(root, key, view["outstanding"][0]["revision"])
        approve(root, "first", "task", "Label", self.day)
        self.assertEqual(lookup(root, key)["status"], "done")
        self.assertFalse(briefing(root, self.day)["outstanding"])

    def test_conflict(self):
        root = self.root
        capture(root, "64 GB", "first")
        approve(root, "first", "knowledge", "RAM")
        capture(root, "32 GB", "second")
        with self.assertRaises(SchemaError):
            approve(root, "second", "knowledge", " ram ")
        self.assertEqual(briefing(root, self.day)["pending"], ["second"])
        self.assertEqual(lookup(root, "knowledge-first")["body"], "64 GB")

    def test_reject_invalid(self):
        root = self.root
        for key in ("../escape", "a/b"):
            with self.assertRaises(SchemaError):
                capture(root, "test", key)
        capture(root, "test", "one")
        with self.assertRaises(SchemaError):
            capture(root, "changed", "one")
        with self.assertRaises(SchemaError):
            approve(root, "one", "task", "test", "2026-02-30")
        validate(root)

    def test_worker_restart(self):
        from contextlib import closing
        from worker import connect, daily, enqueue, run
        import workflow
        root = self.root
        capture(root, "64 GB RAM. Install Ollama. Configure backups.", "server")
        with closing(connect(root)) as db:
            for kind, quote in [("knowledge", "64 GB RAM"), ("task", "Install Ollama"),
                                ("task", "Configure backups")]:
                enqueue(db, root, "server", kind, quote, quote)
            with self.assertRaises(SchemaError):
                enqueue(db, root, "server", "task", "Invented", "Not present")

            def crash(*args, **kwargs):
                workflow.create(*args, **kwargs)
                raise OSError("simulated interruption")

            with patch("worker.create", crash), self.assertRaises(OSError):
                run(db, root)
        with closing(connect(root)) as db:
            self.assertEqual(list(run(db, root).values()), ["applied"] * 3)
            self.assertEqual(len(run(db, root)), 3)
            self.assertEqual(len(search(root, "RAM")), 1)
            self.assertEqual(len(daily(db, root, self.day)["outstanding"]), 2)
        with closing(connect(root)) as db:
            self.assertIsNone(daily(db, root, self.day))
            capture(root, "32 GB RAM", "other")
            key = enqueue(db, root, "other", "knowledge", "64 GB RAM", "32 GB RAM")
            self.assertEqual(run(db, root)[key], "review")
            self.assertEqual(briefing(root, self.day)["pending"], ["other"])

    def test_save_search_retry_and_conflict(self):
        root = self.root
        with locked(root):
            key = save(root, "one", "knowledge", "Supply", "Turquoise\r\nbox")
            self.assertEqual(search(root, "turquoise")[0]["id"], key)
            self.assertTrue((root / "inbox/save-one.md").read_bytes().endswith(b"Turquoise\r\nbox"))
            self.assertEqual(save(root, "one", "knowledge", "Supply", "Turquoise\r\nbox"), key)
            for args in [("one", "knowledge", "Supply", "changed"),
                         ("one", "task", "Supply", "Turquoise\r\nbox"),
                         ("two", "knowledge", "SUPPLY", "conflict"),
                         ("../bad", "task", "Bad", "input")]:
                with self.assertRaises(SchemaError):
                    save(root, *args)
            self.assertFalse(briefing(root, self.day)["pending"])

    def test_save_task_resume(self):
        root = self.root
        with locked(root):
            args = (root, "two", "task", "Call", "Call tomorrow")
            with self.assertRaises(ValueError):
                save(*args, "2026-02-30")
            self.assertFalse(list((root / "inbox").iterdir()))
            with patch("workflow.approve", side_effect=OSError), self.assertRaises(OSError):
                save(*args, self.day)
            self.assertEqual(briefing(root, self.day)["pending"], ["save-two"])
            key = save(*args, self.day)
            item, = briefing(root, self.day)["outstanding"]
            self.assertEqual(item["due_date"], self.day)
            complete(root, key, item["revision"])
            save(*args, self.day)
            self.assertFalse(briefing(root, self.day)["outstanding"])
