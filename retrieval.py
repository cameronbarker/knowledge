"""Offline keyword discovery over a stable, explicitly selected general vault."""
import argparse
import json
import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from integrity import inventory, regular
from metadata import HEADER_LIMIT, ID, SchemaError, read_record, require
from vault import validate

ACTIVE = ("knowledge", "projects", "tasks")


STATUSES = ("open", "in_progress", "done", "cancelled")


def active_records(root, *, tasks_only=False):
    inventory(root)
    validate(root)
    for folder in (("tasks",) if tasks_only else ACTIVE):
        for path in sorted((root / folder).iterdir()):
            regular(path)
            yield read_record(path, folder), path


def body_text(path):
    with path.open(encoding="utf-8-sig") as stream:
        header = stream.read(HEADER_LIMIT + 5)
        _, _, start = header.partition("\n---\n")
        return start + stream.read()


def documents(root):
    for record, path in active_records(root):
        yield record, path, body_text(path)


def citation(record):
    return {field: record[field] for field in ("id", "type", "title", "sources")}


def lookup(root, record_id):
    require(ID.fullmatch(record_id), "invalid record ID")
    for record, path in active_records(root):
        if record["id"] == record_id:
            return {**record, "body": body_text(path)}
    raise SchemaError("active record unavailable")


def tasks(root, status="outstanding", due_through=None):
    require(status in (*STATUSES, "all", "outstanding"), "invalid task status")
    if due_through is not None:
        try:
            canonical = date.fromisoformat(due_through).isoformat()
        except ValueError as exc:
            raise SchemaError("expected YYYY-MM-DD") from exc
        require(canonical == due_through, "expected YYYY-MM-DD")
    allowed = STATUSES if status == "all" else (
        ("open", "in_progress") if status == "outstanding" else (status,))
    results = []
    for record, _ in active_records(root, tasks_only=True):
        due = record.get("due_date")
        if record["status"] not in allowed or (due_through and (not due or due > due_through)):
            continue
        results.append({**citation(record), "status": record["status"], "due_date": due})
    return sorted(results, key=lambda item: (item["due_date"] is None, item["due_date"], item["id"]))


def search(root, query, limit=5, *, snippets=False):
    require(1 <= limit <= 20, "limit must be 1 to 20")
    require(0 < len(query) <= 256, "query must be 1 to 256 characters")
    words = re.findall(r"[^\W_]+", query)
    require(words, "enter at least one word")
    # Treat even FTS operators as literal words.
    expression = " AND ".join(f'"{word}"' for word in words)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("CREATE VIRTUAL TABLE docs USING fts5(title, tags, body)")
        paths = {}
        for record, path, body in documents(root):
            cursor = db.execute("INSERT INTO docs VALUES (?, ?, ?)",
                                (record["title"], " ".join(record.get("tags", [])), body))
            paths[cursor.lastrowid] = (path, record["id"])
        rows = db.execute("""SELECT rowid, snippet(docs, 2, '', '', '…', 24)
                             FROM docs WHERE docs MATCH ?
                             ORDER BY bm25(docs, 5, 2, 1), rowid LIMIT ?""",
                          (expression, limit))
        results = []
        for rowid, excerpt in rows:
            path, expected = paths[rowid]
            regular(path)
            current = read_record(path, path.parent.name)
            require(current["id"] == expected, "record changed during search")
            result = citation(current)
            if snippets:
                result["snippet"] = excerpt[:320]
            results.append(result)
        return results


def main():
    from default_vault import args_with_vault
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("query", nargs="?")
    mode.add_argument("--get", metavar="ID", help="read one active record")
    mode.add_argument("--tasks", action="store_true", help="list outstanding tasks by default")
    parser.add_argument("--status", choices=("outstanding", "all", *STATUSES))
    parser.add_argument("--due-through", metavar="YYYY-MM-DD")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--snippets", action="store_true")
    args = parser.parse_args(args_with_vault())
    if not args.tasks and (args.status or args.due_through is not None):
        parser.error("task filters require --tasks")
    if args.query is None and (args.limit is not None or args.snippets):
        parser.error("--limit and --snippets require a search query")
    try:
        if args.tasks:
            result = tasks(args.vault, args.status or "outstanding", args.due_through)
        elif args.get is not None:
            result = lookup(args.vault, args.get)
        else:
            result = search(args.vault, args.query, 5 if args.limit is None else args.limit,
                            snippets=args.snippets)
        print(json.dumps(result, indent=2))
    except SchemaError as exc:
        parser.exit(1, f"Retrieval failed: {exc}\n")
    except (OSError, ValueError, sqlite3.Error):
        parser.exit(1, "Retrieval failed. Validate the vault and check SQLite FTS5 availability.\n")


if __name__ == "__main__":
    main()
