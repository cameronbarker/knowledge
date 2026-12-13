import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from venice import chat, settings


class VeniceTests(unittest.TestCase):
    @patch.dict("os.environ", {}, clear=True)
    def test_config(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".env"
            with self.assertRaises(ValueError):
                settings(path, "CUSTOM", None)
            path.write_text("CUSTOM=fixture\nVENICE_MODEL=sample\n")
            self.assertEqual(settings(path, "CUSTOM", None), ("fixture", "sample"))

    @patch("venice.HTTPSConnection")
    def test_chat(self, connect):
        conn = connect.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"choices":[{"message":{"content":"ok"}}]}'
        self.assertEqual(chat("hello", "fixture", "sample"), "ok")
        connect.assert_called_once_with("api.venice.ai", timeout=30)
        args = conn.request.call_args.args
        self.assertEqual(args[:2], ("POST", "/api/v1/chat/completions"))
        self.assertEqual(json.loads(args[2])["messages"], [{"role":"user","content":"hello"}])
        self.assertEqual(args[3]["Authorization"], "Bearer fixture")
        chat("box", "fixture", "sample", [{"id":"box1"}])
        self.assertIn("box1", conn.request.call_args.args[2])
        response.status = 302
        with self.assertRaises(RuntimeError):
            chat("hello", "fixture", "sample")
        self.assertEqual(conn.request.call_count, 3)
        self.assertEqual(conn.close.call_count, 3)
