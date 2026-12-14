import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import venice
from knowledge_tools import dispatch
from manage import apply_approved, snapshot
from vault import initialize
from workflow import capture, save


class WorkflowSearchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "general"
        initialize(self.root)
        self.key = save(self.root, "bike", "knowledge", "Commute", "Bike maintenance and tire pressure.")
        capture(self.root, "Bicycle", "new")

    @patch("qmd_adapter.shutil.which", return_value=None)
    def test_missing_executable(self, which):
        query = dict(action="search", query="bike")
        self.assertEqual(dispatch(self.root, query)[0]["id"], self.key)
        with self.assertRaises(ValueError):
            dispatch(self.root, query, semantic=True)

    def venice_search(self, text, *flags):
        argv = ["venice.py", "--share-search", str(self.root), *flags]
        with patch("sys.argv", argv), patch("sys.stdin", io.TextIOWrapper(io.BytesIO(text.encode()))), \
                patch("venice.settings", return_value=("fixture", "sample")), \
                patch("venice.chat", return_value="ok") as chat, patch("builtins.print"):
            venice.main()
        return chat.call_args.args[-1]

    @unittest.skipUnless(os.getenv("RUN_QMD") == "1", "requires QMD")
    def test_question_and_refresh_after_manager_update(self):
        with patch("qmd_adapter.search", side_effect=AssertionError):
            hits = self.venice_search("What is my bike pressure?")
            self.assertEqual(hits[0]["id"], self.key)
            capture(self.root, "Bike now has titanium wheels", "upgrade")
            view = snapshot(self.root, "upgrade")
            action = dict(action="update", title="Commute", tags=[], target=self.key,
                          quote=view["capture"])
            apply_approved(self.root, view, action)
            hit, = self.venice_search("titanium")
            self.assertIn("titanium", hit["snippet"])
            self.assertIn("upgrade", hit["sources"])
            self.assertFalse(dispatch(self.root, dict(action="search", query="bicycle")))

    @unittest.skipUnless(os.getenv("RUN_QMD") == "1" and os.getenv("QMD_TEST_MODEL"), "requires GGUF")
    def test_both_semantic_paths(self):
        with patch.dict(os.environ, QMD_EMBED_MODEL=os.environ["QMD_TEST_MODEL"]):
            self.assertIn(self.key, snapshot(self.root, "new", semantic=True)["matches"])
            hits = self.venice_search("bicycle", "--semantic")
            self.assertEqual(hits[0]["id"], self.key)
            self.assertIn("Bike", hits[0]["snippet"])
