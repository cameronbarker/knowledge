"""Version 1 front matter. Errors never interpolate record values."""
import re
from datetime import date, datetime

import yaml

HEADER_LIMIT = 16384
COMMON = set("id type schema_version title created_at updated_at sensitivity sources".split())
OPTIONAL = {"tags", "related"}
# type -> (home, additional required fields, additional optional fields)
SCHEMAS = {
    "inbox": ("inbox", {"channel"}, {"attachment", "attachment_sha256"}),
    "knowledge": ("knowledge", set(), set()),
    "project": ("projects", set(), set()),
    "task": ("tasks", {"status"}, {"due_date", "project_id", "completed_at"}),
}
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
ASSET = re.compile(r"assets/[A-Za-z0-9][A-Za-z0-9._-]{0,254}")


def require(condition, message):
    if not condition:
        raise SchemaError(message)


class SchemaError(ValueError):
    """Safe to display without disclosing input."""


class Loader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        require(not self.check_event(yaml.AliasEvent), "YAML aliases forbidden")
        return super().compose_node(parent, index)

    def construct_object(self, node, deep=False):
        allowed = {"scalar": ("str", "int"), "mapping": ("map",), "sequence": ("seq",)}
        require(node.tag in ("tag:yaml.org,2002:" + t for t in allowed[node.id]),
                "unsupported YAML type")
        if node.tag == "tag:yaml.org,2002:int":
            require(node.value == "1", "only schema version 1 is supported")
        result = super().construct_object(node, deep=deep)
        if isinstance(result, str):
            require("\x00" not in result, "null character in metadata")
            result.encode("utf-8")  # Escaped surrogate values must also be valid UTF-8.
        return result

    def construct_mapping(self, node, deep=False):
        result = {}
        for key, value in node.value:
            name = self.construct_object(key)
            require(isinstance(name, str) and name not in result,
                    f"invalid or duplicate key on line {key.start_mark.line + 2}")
            result[name] = self.construct_object(value, deep=deep)
        return result


def timestamp(value):
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z", value),
            "expected quoted UTC timestamp")
    try:
        return datetime.fromisoformat(value[:-1])
    except ValueError as exc:
        raise SchemaError("invalid calendar date or time") from exc


def read_record(path, folder):
    """Limit header allocation while checking UTF-8 through the end of the body."""
    with path.open(encoding="utf-8-sig") as stream:
        limit = HEADER_LIMIT + len("\n---\n")
        prefix = stream.read(limit)
        if len(prefix) < limit and prefix.endswith("\n---"):
            prefix += "\n"  # Closing delimiter at EOF without a trailing newline.
        header, marker, body = prefix.partition("\n---\n")
        require(header.startswith("---\n") and marker, "missing or oversized front matter")
        has_text = bool(body.strip())
        for chunk in iter(lambda: stream.read(65536), ""):
            if not has_text:
                has_text = bool(chunk.strip())
    return parse_header(header[4:], folder, has_text)


def parse_header(header, folder, has_text):
    try:
        data = yaml.load(header, Loader=Loader)
    except SchemaError as exc:
        raise SchemaError(f"invalid YAML: {exc}") from exc
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        location = f" near line {mark.line + 2}" if mark is not None else ""
        raise SchemaError("invalid YAML" + location) from exc
    except (RecursionError, TypeError, ValueError, OverflowError, KeyError) as exc:
        raise SchemaError("invalid YAML") from exc
    require(isinstance(data, dict), "expected mapping")
    kind = data.get("type")
    require(isinstance(kind, str) and kind in SCHEMAS, "unknown type")
    home, required, optional = SCHEMAS[kind]
    require(folder in (home, "archive"), "wrong folder")
    missing = (COMMON | required) - data.keys()
    require(not missing, "missing fields: " + ", ".join(sorted(missing)))
    require(data.keys() <= COMMON | OPTIONAL | required | optional, "unknown field")
    for key, value in data.items():
        if key in ("sources", "related", "tags"):
            require(isinstance(value, list) and all(isinstance(x, str) and x.strip()
                    for x in value) and len(set(value)) == len(value), "invalid list")
        elif key == "schema_version":
            require(type(value) is int and value == 1, "unsupported schema version")
        else:
            require(isinstance(value, str) and value.strip(), "expected nonempty string")

    require(ID.fullmatch(data["id"]), "invalid ID")
    require(data["sensitivity"] == "general", "invalid sensitivity")
    created = timestamp(data["created_at"])
    updated = timestamp(data["updated_at"])
    require(created <= updated, "invalid revision time")
    if kind == "inbox":
        require(not data["sources"] and created == updated, "invalid original metadata")
        require(has_text or "attachment" in data, "empty capture")
        require(("attachment" in data) == ("attachment_sha256" in data),
                "attachment and SHA-256 must be supplied together")
        if "attachment" in data:
            require(re.fullmatch("[0-9a-f]{64}", data["attachment_sha256"]),
                    "invalid attachment SHA-256")
            require(ASSET.fullmatch(data["attachment"]), "unsafe attachment")
    else:
        require(data["sources"], "missing provenance")
    if kind == "task":
        require(data["status"] in ("open", "in_progress", "done", "cancelled"), "invalid status")
        if "due_date" in data:
            due = data["due_date"]
            try:
                canonical = date.fromisoformat(due).isoformat()
            except ValueError as exc:
                raise SchemaError("invalid due date") from exc
            require(canonical == due, "invalid due date")
        if "completed_at" in data:
            require(data["status"] == "done" and created <= timestamp(data["completed_at"]) <= updated,
                    "invalid completion")
    return data
