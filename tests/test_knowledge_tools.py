import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from vault import initialize


class ToolTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "general"
        initialize(self.root)

    def call(self, action, *, write=False, denied=False, **params):
        cmd = [sys.executable, "-B", Path(__file__).resolve().parents[1] / "knowledge_tools.py",
               self.root]
        if write:
            cmd.append("--allow-write")
        proc = subprocess.run(cmd, input=json.dumps(dict(action=action, **params)),
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, int(denied), proc.stderr)
        self.assertFalse(proc.stderr)
        return json.loads(proc.stdout)["error" if denied else "result"]

    def test_round_trip(self):
        note = dict(request_id="a", title="Box", text="Cerulean label")
        self.call("note", denied=True, **note)
        self.assertEqual(self.call("search", query="cerulean"), [])
        saved = self.call("note", write=True, **note)
        hit, = self.call("search", query="cerulean")
        self.assertEqual(hit["id"], saved["id"])
        self.assertEqual(self.call("read", **saved)["body"], note["text"])
        self.call("read", id=hit["sources"][0], denied=True)
        self.call("search", query="label", vault="/tmp", denied=True)
        self.call("task", write=True, request_id="b", title="Call", text="Call Sam")
        task, = self.call("tasks")
        self.call("complete", write=True, id=task["id"], revision="old", denied=True)
        self.call("complete", write=True, id=task["id"], revision=task["revision"])
        self.assertEqual(self.call("tasks"), [])
