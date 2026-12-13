import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from manage import apply_approved, proposals, snapshot
from metadata import SchemaError
from retrieval import lookup, tasks
from vault import initialize, validate
from workflow import capture, save


class ManagerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "general"
        initialize(self.root)
        self.target = save(self.root, "first", "knowledge", "Server", "Server has 32 GB")
        capture(self.root, "Server upgraded to 64 GB. Call Sam. Check fans.", "new")
        self.view = snapshot(self.root, "new")
        self.update = dict(action="update", title="Server", target=self.target,
                           tags=["hardware"], quote="Server upgraded to 64 GB.")

    def test_review_and_apply(self):
        actions = [self.update] + [dict(action="task", title=t, quote=t, tags=[], target="")
                                   for t in ("Call Sam", "Check fans")]
        with patch("manage.chat", return_value=json.dumps(actions)):
            result = proposals(self.view, "fixture", "sample")
        self.assertFalse(tasks(self.root))
        for action in result:
            apply_approved(self.root, self.view, action)
            with self.assertRaises(SchemaError):
                apply_approved(self.root, self.view, action)
        current = lookup(self.root, self.target)
        self.assertTrue(current["body"].startswith("Server upgraded to 64 GB"))
        self.assertIn("32 GB", current["body"])
        self.assertEqual(current["sources"], ["save-first", "new"])
        self.assertEqual(current["tags"], ["hardware"])
        self.assertEqual(len(tasks(self.root)), 2)
        validate(self.root)

    def test_duplicate_and_stale_review(self):
        capture(self.root, "Server has 32 GB", "again")
        duplicate = dict(self.update, action="duplicate", quote="Server has 32 GB")
        apply_approved(self.root, snapshot(self.root, "again"), duplicate)
        self.assertEqual(lookup(self.root, self.target)["body"], "Server has 32 GB")
        self.assertIn("again", lookup(self.root, self.target)["sources"])
        with self.assertRaises(SchemaError):
            apply_approved(self.root, self.view, self.update)

    def test_block_untrusted_changes(self):
        for change in [dict(action="delete"), dict(action="conflict"), dict(target="../secret"),
                       dict(quote="made up"), dict(path="/tmp"), dict(tags=[1]),
                       dict(action="note", target="")]:
            with self.assertRaises(SchemaError):
                apply_approved(self.root, self.view, dict(self.update, **change))
        with patch("manage.chat", return_value=json.dumps([self.update, {}])):
            with self.assertRaises(SchemaError):
                proposals(self.view, "fixture", "sample")
        self.assertEqual(lookup(self.root, self.target)["sources"], ["save-first"])

    def test_new_note_and_changed_capture(self):
        note = dict(self.update, action="note", title="Upgrade", target="")
        key = apply_approved(self.root, self.view, note)
        self.assertEqual(lookup(self.root, key)["tags"], ["hardware"])
        path = self.root / "inbox/new.md"
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaises(SchemaError):
            apply_approved(self.root, self.view, self.update)

    def test_interactive_review(self):
        from manage import main
        args = ["manage.py", str(self.root), "new", "--share"]
        with patch("sys.argv", args), patch("builtins.print"), patch("manage.settings", return_value=("fixture", "sample")), patch("manage.chat", return_value=json.dumps([self.update])) as chat:
            with patch("builtins.input", side_effect=["n"]):
                main()
            chat.assert_not_called()
            with patch("builtins.input", side_effect=["y", "n"]):
                main()
            self.assertNotIn("new", lookup(self.root, self.target)["sources"])
            with patch("builtins.input", side_effect=["y", "y"]):
                main()
            self.assertIn("new", lookup(self.root, self.target)["sources"])

    def test_provider_failure_preserves_capture(self):
        from manage import main
        args = ["manage.py", str(self.root), "later", "--share", "--new"]
        with patch("sys.argv", args), patch("builtins.print"), patch("sys.stderr"), patch("builtins.input", side_effect=["Remember this", "y"]), patch("manage.settings", side_effect=ValueError):
            with self.assertRaises(SystemExit):
                main()
        self.assertEqual(snapshot(self.root, "later")["capture"], "Remember this")
