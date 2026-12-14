"""Seven Atlas scenarios using a disposable vault and real QMD."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import manage
import venice
from knowledge_tools import dispatch
from metadata import SchemaError
from retrieval import lookup
from vault import initialize, validate
from workflow import capture, locked

ROOT = Path(__file__).resolve().parents[1]
FACT = "My home server Atlas runs Ubuntu with 32 GB RAM and a 2 TB SSD."
START = FACT + " I need to install Docker and configure Tailscale."
UPGRADE = "I upgraded Atlas from 32 GB to 64 GB RAM."
CONFLICT = "Atlas has 16 GB RAM."


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def fixture_reply(prompt, key, model, hits=None):
    """Simulate only the provider boundary, using actual local IDs."""
    if hits is not None:
        note = next(hit for hit in hits if hit["type"] == "knowledge")
        ram = 64 if "64 GB" in note["snippet"] else 32
        return f"Atlas runs Ubuntu with {ram} GB RAM and a 2 TB SSD [{note['id']}]"
    data = json.loads(prompt.split(manage.RULES, 1)[1])
    text = data["capture"]

    def action(op, quote, title, target=""):
        return dict(action=op, quote=quote, title=title, target=target, tags=["infrastructure"])

    if text == START:
        return json.dumps([action("note", FACT, "Atlas"),
                           action("task", "install Docker", "Install Docker"),
                           action("task", "configure Tailscale", "Configure Tailscale")])
    target, item = next((k, v) for k, v in data["candidates"].items() if v["type"] == "knowledge")
    op = "conflict" if text == CONFLICT else "duplicate" if text in item["excerpt"] else "update"
    return json.dumps([action(op, text, item["title"], target)])


class Trial:
    def __init__(self, root, credentials):
        self.root = root
        self.credentials = credentials
        initialize(root)

    def plan(self, source, text):
        with locked(self.root):
            capture(self.root, text, source)
            view = manage.snapshot(self.root, source, semantic=True)
        return view, manage.proposals(view, *self.credentials)

    def initial(self):
        view, plan = self.plan("original", START)
        check(sorted(p["action"] for p in plan) == ["note", "task", "task"],
              "expected one note and two tasks")
        note = next(p for p in plan if p["action"] == "note")
        check(note["tags"] and all(s in note["quote"].lower() for s in ("atlas", "ubuntu", "32", "2 tb")),
              "missing category or server specifications")
        for p in plan:
            key = manage.apply_approved(self.root, view, p)
            if p is note:
                self.key = key
        check((self.root / "inbox/original.md").read_bytes().endswith(START.encode()),
              "original text changed")

    def answer(self, fresh=False):
        question = "What are the current specs of my home server? Cite the exact record ID. Omit old values."
        request = dict(action="search", query=question)
        if fresh:
            proc = subprocess.run([sys.executable, "-B", ROOT / "knowledge_tools.py", self.root,
                                   "--semantic"], input=json.dumps(request), text=True,
                                  capture_output=True, timeout=330, check=True,
                                  env={"PATH": os.environ["PATH"], "QMD_EMBED_MODEL": os.environ["QMD_EMBED_MODEL"]})
            hits = json.loads(proc.stdout)["result"]
        else:
            hits = dispatch(self.root, request, semantic=True)
        check(any(h["id"] == self.key for h in hits), "QMD missed Atlas")
        reply = venice.chat(question, *self.credentials, hits)
        check(self.key in reply, "answer omitted the Atlas record ID")
        ram = "64" if fresh else "32"
        check(all(re.search(pattern, reply, re.I) for pattern in ("Ubuntu", ram + r"\s*GB", r"2\s*TB")),
              "answer missing current specifications")
        if fresh:
            check(not re.search(r"(16|32)\s*GB", reply, re.I), "answer includes obsolete RAM")

    def change(self, source, text, expected):
        view, plan = self.plan(source, text)
        check(len(plan) == 1 and plan[0]["action"] == expected and plan[0]["target"] == self.key,
              f"expected a single {expected} proposal for Atlas")
        before = lookup(self.root, self.key)
        if expected == "conflict":
            try:
                manage.apply_approved(self.root, view, plan[0])
            except SchemaError:
                check(lookup(self.root, self.key) == before, "conflict changed Atlas")
                return
            raise AssertionError("conflict was applied")
        manage.apply_approved(self.root, view, plan[0])
        after = lookup(self.root, self.key)
        check(after["sources"] == before["sources"] + [source], "missing source history")
        check(len(list((self.root / "knowledge").glob("*.md"))) == 1, "extra knowledge record")
        if expected == "duplicate":
            check(after["body"] == before["body"], "duplicate changed the body")
        else:
            check("64 GB" in after["body"] and before["body"] in after["body"], "update lost history")

    def tasks(self):
        items = dispatch(self.root, {"action": "tasks"})
        check(len(items) == 2, "expected two open tasks")
        docker, = [t for t in items if "docker" in t["title"].lower()]
        dispatch(self.root, dict(action="complete", id=docker["id"], revision=docker["revision"]),
                 allow_write=True)
        remaining = dispatch(self.root, {"action": "tasks"})
        check(len(remaining) == 1 and "tailscale" in remaining[0]["title"].lower(),
              "expected only Tailscale to remain")

    def run(self):
        cases = [
            ("Capture and categorize", self.initial, []),
            ("Retrieve and cite specs", self.answer, [1]),
            ("Update RAM with history", lambda: self.change("upgrade", UPGRADE, "update"), [1]),
            ("List and complete tasks", self.tasks, [1]),
            ("Protect against contradiction", lambda: self.change("disputed", CONFLICT, "conflict"), [3]),
            ("Link repeated information", lambda: self.change("repeat", UPGRADE, "duplicate"), [3]),
            ("Retrieve after restart", lambda: self.answer(fresh=True), [3]),
        ]
        passed = set()
        skipped = 0
        for number, (name, run, needs) in enumerate(cases, 1):
            if not passed.issuperset(needs):
                print(f"SKIP {number} {name} (prerequisite failed)")
                skipped += 1
                continue
            try:
                run()
                validate(self.root)
            except Exception as exc:
                # Never print provider content, credentials or subprocess output.
                reason = str(exc) if isinstance(exc, AssertionError) else type(exc).__name__
                print(f"FAIL {number} {name} ({reason})")
            else:
                passed.add(number)
                print(f"PASS {number} {name}")
        print(f"{len(passed)} passed, {len(cases)-len(passed)-skipped} failed, {skipped} skipped")
        return int(len(passed) != len(cases))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="simulate Venice without loading credentials")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--key-name", default="VENICE_API_KEY")
    parser.add_argument("--model")
    args = parser.parse_args()
    model = Path(os.getenv("QMD_EMBED_MODEL") or ROOT / ".models/embedding.gguf")
    if not shutil.which("qmd") or not model.is_absolute() or not model.is_file():
        parser.error("Install QMD and set QMD_EMBED_MODEL to an absolute local GGUF path.")
    os.environ["QMD_EMBED_MODEL"] = str(model)
    with tempfile.TemporaryDirectory(prefix="atlas-e2e-") as folder:
        root = Path(folder) / "general"
        if args.offline:
            print("OFFLINE | simulated Venice, real QMD")
            with patch("manage.chat", fixture_reply), patch("venice.chat", fixture_reply):
                return Trial(root, ("fixture", "fixture")).run()
        try:
            credentials = venice.settings(args.env_file, args.key_name, args.model)
        except (OSError, ValueError):
            parser.error("Check Venice key and model settings or use --offline.")
        print("LIVE | real QMD and up to six billable Venice requests using synthetic records")
        return Trial(root, credentials).run()


if __name__ == "__main__":
    sys.exit(main())
