"""Opt-in upstream smoke checks against disposable synthetic data only."""
import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from qmd_adapter import resolve, stage
from vault import initialize


async def check_stdio(test, mode="lex", term="blue"):
    proc = await asyncio.create_subprocess_exec(
        *test.command, "mcp", cwd=test.home, env=test.env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)

    async def send(method, params, request_id=None):
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if request_id is not None:
            msg["id"] = request_id
        proc.stdin.write((json.dumps(msg) + "\n").encode())
        await proc.stdin.drain()
        if request_id is None:
            return
        while line := await proc.stdout.readline():
            reply = json.loads(line)
            if reply.get("id") == request_id:
                return reply["result"]
        raise RuntimeError("MCP process closed before replying")

    try:
        await send("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "fixture-check", "version": "1"}}, 1)
        await send("notifications/initialized", {})
        result = await send("tools/list", {}, 2)
        names = {tool["name"] for tool in result["tools"]}
        test.assertTrue({"query", "get", "status"} <= names)

        query = {"searches": [{"type": mode, "query": term}],
                 "collections": ["general"], "rerank": False, "limit": 5}
        response = await send("tools/call", {"name": "query", "arguments": query}, 3)
        test.assertFalse(response.get("isError"))
        hits = response["structuredContent"]["results"]
        test.assertTrue(hits)
        expected = next(path for path in test.collection.glob("*.md")
                        if "Synthetic knowledge" in path.read_text())
        display = "general/" + expected.name
        test.assertEqual(hits[0]["file"], display)
        citations = resolve(test.root, [{"file": "qmd://" + display}])
        test.assertEqual(citations[0]["id"], "sample-knowledge")
        args = {"file": display, "lineNumbers": False}
        document = await send("tools/call", {"name": "get", "arguments": args}, 4)
        test.assertFalse(document.get("isError"))
        resource = document["content"][0]["resource"]
        test.assertEqual(resource["text"], expected.read_text())

        outside = test.home / "excluded.md"
        outside.write_text("Synthetic unindexed record")
        denied = await send("tools/call", {"name": "get",
                            "arguments": {"file": str(outside)}}, 5)
        test.assertTrue(denied.get("isError"))
        test.assertNotIn(outside.read_text(), json.dumps(denied))
    finally:
        if proc.returncode is None:
            proc.kill()
        await proc.wait()


@unittest.skipUnless(os.environ.get("RUN_QMD") == "1", "opt in with RUN_QMD=1")
class QmdTests(unittest.TestCase):
    def setUp(self):
        executable = shutil.which("qmd")
        self.assertIsNotNone(executable, "QMD unavailable on PATH")
        self.command = [executable, "--index", "fixture"]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = {"PATH": os.environ["PATH"], "HOME": temp.name,
                    "XDG_CONFIG_HOME": str(self.home / "config"),
                    "XDG_CACHE_HOME": str(self.home / "cache"), "QMD_FORCE_CPU": "1"}
        if self._testMethodName == "test_semantic":
            self.env["QMD_EMBED_MODEL"] = str(Path(os.environ["QMD_TEST_MODEL"]).resolve(strict=True))
        root = self.home / "general"
        initialize(root)
        shutil.copytree(Path(__file__).parent / "fixtures", root, dirs_exist_ok=True)
        self.collection = self.home / "active"
        self.root = root
        stage(root, self.collection)
        self.qmd("collection", "add", str(self.collection), "--name", "general")

    def qmd(self, *args):
        return subprocess.run([*self.command, *args], cwd=self.home, env=self.env,
                              capture_output=True, timeout=90, check=True).stdout

    def test_keyword_refresh(self):
        def results(word):
            hits = json.loads(self.qmd("search", word, "-c", "general", "--json", "-n", "5"))
            return resolve(self.root, hits)
        self.assertEqual(results("blue")[0]["id"], "sample-knowledge")
        note = self.root / "knowledge/sample.md"
        note.write_text(note.read_text().replace("blue", "violet"))
        shutil.rmtree(self.collection)
        stage(self.root, self.collection)
        self.qmd("update")
        self.assertEqual(results("violet")[0]["id"], "sample-knowledge")
        self.assertFalse(results("blue"))

    def test_fresh_index(self):
        def search():
            return resolve(self.root, json.loads(self.qmd("search", "blue", "--json")))
        original = search()
        self.assertEqual(original[0]["id"], "sample-knowledge")
        self.env["XDG_CACHE_HOME"] = str(self.home / "fresh-cache")
        self.env["XDG_CONFIG_HOME"] = str(self.home / "fresh-config")
        self.qmd("collection", "add", str(self.collection), "--name", "general")
        self.assertEqual(search(), original)

    def test_stdio_query_and_get(self):
        asyncio.run(asyncio.wait_for(check_stdio(self), 45))

    @unittest.skipUnless(os.environ.get("QMD_TEST_MODEL"), "provide a local GGUF file")
    def test_semantic(self):
        note = self.root / "knowledge/sample.md"
        note.write_text(note.read_text().replace("The sample box is blue.",
                                                 "Bike maintenance and tire pressure."))
        shutil.rmtree(self.collection)
        stage(self.root, self.collection)
        self.qmd("update")
        self.qmd("embed", "-c", "general")
        asyncio.run(asyncio.wait_for(check_stdio(self, "vec", "bicycle"), 60))
