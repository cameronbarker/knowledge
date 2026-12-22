"""Trusted local operator commands for one private general vault."""
import argparse
import fcntl
import json
import os
import sys
import tempfile
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

import yaml

from integrity import inventory, sha256
from metadata import HEADER_LIMIT, ID, SchemaError, parse_header, read_record, require
from retrieval import body_text, tasks
from vault import validate


def now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@contextmanager
def locked(root):
    inventory(root, private=True)
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        validate(root)
        yield
    finally:
        os.close(fd)


def publish(root, path, record, body, expected=None):
    header = yaml.safe_dump(record, allow_unicode=True, sort_keys=False)
    require(parse_header(header, path.parent.name, bool(body.strip())) == record,
            "invalid serialized record")
    require(len(header) + 4 <= HEADER_LIMIT, "header too large")
    # Keep in-progress writes outside the validated tree on the same filesystem.
    with tempfile.NamedTemporaryFile(dir=root.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(("---\n" + header + "---\n" + body).encode())
            stream.flush()
            os.fsync(stream.fileno())
            if expected is None:
                require(not path.exists(), "destination occupied")
            else:
                require(sha256(path) == expected, "revision changed")
            os.replace(temp, path)
            fd = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temp.unlink(missing_ok=True)


def records(root):
    return {r["id"]: (r, p) for folder in ("inbox", "tasks", "knowledge", "projects", "archive")
            for p in (root / folder).iterdir() for r in [read_record(p, folder)]}


def create(root, key, kind, title, body, sources, **fields):
    folder = {"task": "tasks", "knowledge": "knowledge", "inbox": "inbox"}[kind]
    require(ID.fullmatch(key), "invalid ID")
    stamp = now()
    record = dict(id=key, type=kind, title=title, schema_version=1, sensitivity="general",
                  created_at=stamp, updated_at=stamp, sources=sources, **fields)
    existing = records(root).get(key)
    if existing:
        old, path = existing
        require(path.parent.name == folder and old["title"] == title and
                old["sources"] == sources and old.get("due_date") == fields.get("due_date")
                and path.read_bytes().split(b"\n---\n", 1)[-1] == body.encode(),
                "operation ID conflict")
        return key
    publish(root, root / folder / (key + ".md"), record, body)
    return key


def capture(root, text, key=None):
    require(0 < len(text.encode()) <= 65536 and text.strip(), "invalid capture size")
    require(key is None or 0 < len(key) <= 110, "invalid capture ID")
    return create(root, key or "in-" + uuid4().hex, "inbox", "Local capture", text, [],
                  channel="local")


def save(root, key, kind, title, text, due=None):
    """Save an explicitly requested whole note or task under the caller's lock."""
    require(kind in ("knowledge", "task"), "invalid type")
    require(ID.fullmatch(key) and len(key) <= 100, "invalid request ID")
    require(title.strip() and len(title) <= 160 and "\x00" not in title, "invalid title")
    require(text.strip() and len(text.encode()) <= 65536 and "\x00" not in text, "invalid text")
    if due is not None:
        require(kind == "task" and date.fromisoformat(due).isoformat() == due, "invalid due date")
    source = "save-" + key
    target = kind + "-" + source
    entries = records(root)
    if source in entries:
        require(entries[source][0].get("channel") == f"save-{kind}-{due or 'undated'}",
                "request ID conflict")
    if kind == "knowledge":
        check_title(entries, target, title)
    create(root, source, "inbox", title, text, [], channel=f"save-{kind}-{due or 'undated'}")
    return approve(root, source, kind, title, due)


def check_title(entries, key, title):
    for other, location in entries.values():
        if (location.parent.name == "knowledge" and other["id"] != key
                and other["title"].strip().casefold() == title.strip().casefold()):
            raise SchemaError("existing title requires review")


def approve(root, source, kind, title, due=None):
    require(kind in ("knowledge", "task") and 0 < len(title) <= 160, "invalid approval")
    require(kind == "task" or due is None, "only tasks have dates")
    record, path = records(root).get(source, (None, None))
    require(record and path.parent.name == "inbox", "unknown capture")
    fields = {"status": "open"} if kind == "task" else {}
    if due is not None:
        fields["due_date"] = due
    key = kind + "-" + source
    if kind == "knowledge":
        check_title(records(root), key, title)
    return create(root, key, kind, title, body_text(path), [source], **fields)


def complete(root, key, revision):
    record, path = records(root).get(key, (None, None))
    require(record and path.parent.name == "tasks", "unknown active task")
    require(sha256(path) == revision, "revision changed")
    require(record["status"] in ("open", "in_progress"), "task already closed")
    stamp = now()
    record.update(status="done", updated_at=stamp, completed_at=stamp)
    publish(root, path, record, body_text(path), revision)
    return key


def briefing(root, day):
    entries = records(root)
    used = {source for record, _ in entries.values() for source in record["sources"]}
    pending = sorted(key for key, (_, path) in entries.items()
                     if path.parent.name == "inbox" and key not in used)
    outstanding = tasks(root)
    for item in outstanding:
        item["revision"] = sha256(entries[item["id"]][1])
    return {"date": day, "pending": pending, "outstanding": outstanding,
            "due_or_overdue": [t["id"] for t in outstanding if t["due_date"]
                               and t["due_date"] <= day]}


def main():
    from default_vault import args_with_vault
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("capture")
    add.add_argument("--id")
    direct = commands.add_parser("save")
    direct.add_argument("kind", choices=("knowledge", "task"))
    direct.add_argument("title")
    direct.add_argument("--id", required=True)
    direct.add_argument("--due")
    review = commands.add_parser("approve")
    review.add_argument("source")
    review.add_argument("kind", choices=("knowledge", "task"))
    review.add_argument("title")
    review.add_argument("--due")
    done = commands.add_parser("complete")
    done.add_argument("task")
    done.add_argument("revision")
    commands.add_parser("brief")
    args = parser.parse_args(args_with_vault({"capture", "save", "approve", "complete", "brief"}))
    root = args.vault
    try:
        if args.command in ("capture", "save"):
            text = sys.stdin.buffer.read(65537).decode()
        with locked(root):
            if args.command == "capture":
                result = capture(root, text, args.id)
            elif args.command == "save":
                result = save(root, args.id, args.kind, args.title, text, args.due)
            elif args.command == "approve":
                result = approve(root, args.source, args.kind, args.title, args.due)
            elif args.command == "complete":
                result = complete(root, args.task, args.revision)
            else:
                result = briefing(root, date.today().isoformat())
            validate(root)
        print(json.dumps(result))
    except (ValueError, OSError):
        parser.exit(1, "Operation failed. Check permissions, input, ID and revision. Verify state before retrying.\n")


if __name__ == "__main__":
    main()
