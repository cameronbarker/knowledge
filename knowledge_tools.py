"""One JSON request on stdin from a trusted local client. No network listener."""
import argparse
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

from metadata import require
from retrieval import lookup
from qmd_adapter import search_active
from workflow import briefing, complete, locked, save


def dispatch(root, request, *, allow_write=False, semantic=False):
    require(isinstance(request, dict) and all(isinstance(v, str) for v in request.values()),
            "expected string fields")
    action = request.get("action")
    fields = set(request) - {"action"}
    with locked(root):
        if action == "search" and fields == {"query"}:
            return search_active(root, request["query"], semantic=semantic)
        if action == "read" and fields == {"id"}:
            record = lookup(root, request["id"])
            return {k: record[k] for k in ("id", "title", "type", "sources", "body")}
        if action == "tasks" and not fields:
            return briefing(root, date.today().isoformat())["outstanding"]
        require(allow_write, "writes disabled")
        if action == "complete" and fields == {"id", "revision"}:
            return {"id": complete(root, request["id"], request["revision"])}
        required = {"request_id", "title", "text"}
        if action in ("note", "task") and fields in (required, required | {"due"}):
            kind = "knowledge" if action == "note" else "task"
            return {"id": save(root, request["request_id"], kind, request["title"],
                               request["text"], request.get("due"))}
        raise ValueError("invalid request")


def main():
    from default_vault import DEFAULT_VAULT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", type=Path, nargs="?", default=DEFAULT_VAULT)
    parser.add_argument("--allow-write", action="store_true")
    parser.add_argument("--semantic", action="store_true", help="include local QMD vector matches")
    args = parser.parse_args()
    try:
        data = sys.stdin.buffer.read(524289)
        require(len(data) <= 524288, "request too large")
        request = json.loads(data.decode())
        result = dispatch(args.vault, request, allow_write=args.allow_write, semantic=args.semantic)
        print(json.dumps({"result": result}))
    except (ValueError, OSError, sqlite3.Error, RecursionError):
        print(json.dumps({"error": "Request failed. Check permissions, inputs and current state."}))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
