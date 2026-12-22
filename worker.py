"""Local approved jobs and once-per-day briefing snapshots."""
import argparse
import json
import os
import sqlite3
from contextlib import closing
from datetime import date
from hashlib import sha256
from pathlib import Path

from integrity import inventory, sha256 as file_hash
from metadata import SchemaError, require
from retrieval import body_text
from workflow import briefing, create, locked, records


def connect(root):
    state = root.with_name(root.name + ".state")
    state.mkdir(mode=0o700, exist_ok=True)
    inventory(state, private=True)
    path = state / "jobs.sqlite"
    if not path.exists():
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    db = sqlite3.connect(path)
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, source TEXT, revision TEXT, kind TEXT, title TEXT,
        quote TEXT, due TEXT, status TEXT DEFAULT 'pending')""")
    db.execute("CREATE TABLE IF NOT EXISTS briefs(day TEXT PRIMARY KEY, content TEXT)")
    return db


def source_path(root, source):
    record, path = records(root).get(source, (None, None))
    require(record and path.parent.name == "inbox", "unknown capture")
    return path


def enqueue(db, root, source, kind, title, quote, due=None):
    require(kind in ("task", "knowledge"), "unsupported type")
    require(0 < len(title) <= 160 and title.strip(), "invalid title")
    require(0 < len(quote) <= 65536 and quote.strip(), "invalid quote")
    if due is not None:
        require(kind == "task" and date.fromisoformat(due).isoformat() == due, "invalid due date")
    path = source_path(root, source)
    require(quote in body_text(path), "missing evidence")
    key = "job-" + sha256(json.dumps([source, kind, quote]).encode()).hexdigest()
    values = (source, file_hash(path), kind, title, quote, due)
    with db:
        db.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,?,?,'pending')", (key, *values))
        row = db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
        require(row[1:-1] == values, "approval conflict")
    return key


def run(db, root):
    jobs = db.execute("SELECT * FROM jobs WHERE status='pending' ORDER BY rowid").fetchall()
    for key, source, revision, kind, title, quote, due, _ in jobs:
        try:
            path = source_path(root, source)
            require(file_hash(path) == revision and quote in body_text(path), "source changed")
            for record, location in records(root).values():
                if (location.parent.name != "archive" and record["type"] == kind
                        and record["id"] != key):
                    require(record["title"].strip().casefold() != title.strip().casefold(),
                            "possible duplicate")
            fields = {"status": "open"} if kind == "task" else {}
            if due:
                fields["due_date"] = due
            create(root, key, kind, title, quote, [source], **fields)
            status = "applied"
        except SchemaError:
            status = "review"
        # A crash before this commit replays the same deterministic record ID.
        with db:
            db.execute("UPDATE jobs SET status=? WHERE id=?", (status, key))
    return dict(db.execute("SELECT id,status FROM jobs ORDER BY rowid"))


def daily(db, root, day):
    with db:
        view = briefing(root, day)
        view["jobs"] = dict(db.execute("SELECT id,status FROM jobs WHERE status!='applied'"))
        inserted = db.execute("INSERT OR IGNORE INTO briefs VALUES(?,?)",
                              (day, json.dumps(view))).rowcount
    return view if inserted else None


def main():
    from default_vault import args_with_vault
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("enqueue")
    add.add_argument("source")
    add.add_argument("kind", choices=["task", "knowledge"])
    add.add_argument("title")
    add.add_argument("quote")
    add.add_argument("--due")
    commands.add_parser("run")
    commands.add_parser("daily")
    commands.add_parser("latest")
    args = parser.parse_args(args_with_vault({"enqueue", "run", "daily", "latest"}))
    root = args.vault.absolute()
    try:
        with locked(root), closing(connect(root)) as db:
            if args.command == "enqueue":
                result = enqueue(db, root, args.source, args.kind, args.title, args.quote, args.due)
            elif args.command == "run":
                result = run(db, root)
            elif args.command == "daily":
                result = daily(db, root, date.today().isoformat())
            else:
                row = db.execute("SELECT content FROM briefs ORDER BY day DESC LIMIT 1").fetchone()
                result = json.loads(row[0]) if row else None
            if result is not None:
                print(json.dumps(result))
    except (ValueError, OSError, sqlite3.Error):
        parser.exit(1, "Worker failed. Check state, permissions and approved inputs before retrying.\n")


if __name__ == "__main__":
    main()
