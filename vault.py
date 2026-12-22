"""Offline tools for an explicitly selected, single-writer vault."""
import argparse
import os
from contextlib import ExitStack
from pathlib import Path

from integrity import check_path, compare_trees, inventory, regular, sha256
from metadata import SchemaError, read_record, require

TEMPLATE = Path(__file__).resolve().parent / "templates" / "general"
PAGES = {"AGENTS.md", "index.md"}
FOLDERS = set("inbox projects areas knowledge tasks journal memory archive assets".split())


def initialize(root):
    check_path(root)
    require(not root.exists(), "destination exists")
    check_path(TEMPLATE)
    pages = {}
    for name in PAGES:
        regular(TEMPLATE / name)
        pages[name] = (TEMPLATE / name).read_bytes()
        require(pages[name].strip(), "empty template")
    # Undo only entries created by this invocation. Never recursively remove a tree.
    with ExitStack() as rollback:
        root.mkdir(mode=0o700)
        rollback.callback(root.rmdir)
        for folder in sorted(FOLDERS):
            directory = root / folder
            directory.mkdir(mode=0o700)
            rollback.callback(directory.rmdir)
        for name, content in pages.items():
            path = root / name
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            rollback.callback(path.unlink)
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
        inventory(root, private=True)
        validate(root)
        rollback.pop_all()


def inspect_vault(root, *, hash_captures=False, show_paths=False):
    """Return the validated record count and optional original capture hashes by stable ID."""
    check_path(root)
    names = {entry.name for entry in root.iterdir()}
    require(PAGES | FOLDERS <= names <= PAGES | FOLDERS | {".git"}, "unexpected vault layout")
    if ".git" in names:
        require(not (root / ".git").is_symlink() and (root / ".git").is_dir(), "invalid Git directory")
    for page in PAGES:
        regular(root / page)
    locations = {}
    records = {}
    assets = {}
    captures = {}
    for folder in sorted(FOLDERS):
        directory = root / folder
        require(not directory.is_symlink() and directory.is_dir(), "invalid directory")
        for path in sorted(directory.iterdir()):
            regular(path)
            if path.name == ".gitkeep":
                require(path.stat().st_size == 0, "nonempty vault placeholder")
                continue
            if folder == "assets":
                assets["assets/" + path.name] = None
                continue
            location = ascii(str(path.relative_to(root))) if show_paths else folder
            require(path.suffix == ".md", f"{location}: expected Markdown")
            try:
                data = read_record(path, folder)
            except SchemaError as exc:
                raise SchemaError(f"{location}: {exc}") from exc
            except ValueError as exc:
                raise ValueError(f"{location}: invalid metadata or encoding") from exc
            if data["id"] in records:
                previous = locations[data["id"]]
                raise SchemaError(f"{location}: duplicate ID (first seen in {previous})")
            locations[data["id"]] = location
            records[data["id"]] = data
            if hash_captures and data["type"] == "inbox":
                captures[data["id"]] = sha256(path)

    for key, data in records.items():
        location = locations[key]
        for source in data["sources"]:
            require(source in records and records[source]["type"] == "inbox", f"{location}: invalid source")
        for ref in data.get("related", []):
            require(ref in records and ref != key, f"{location}: invalid relation")
        if "project_id" in data:
            require(records.get(data["project_id"], {}).get("type") == "project", f"{location}: invalid project")
        if "attachment" in data:
            name = data["attachment"]
            require(name in assets, f"{location}: missing attachment")
            if assets[name] is None:
                assets[name] = sha256(root / name)
            require(assets[name] == data["attachment_sha256"], f"{location}: attachment SHA-256 mismatch")
    return len(records), captures


def validate(root, *, baseline=None, show_paths=False):
    if baseline is None:
        return inspect_vault(root, show_paths=show_paths)[0]
    check_path(baseline)
    check_path(root)
    require(not root.samefile(baseline), "choose a separate baseline vault")
    try:
        _, originals = inspect_vault(baseline, hash_captures=True, show_paths=show_paths)
    except ValueError as exc:
        raise SchemaError(f"invalid baseline: {exc}") from exc
    require(originals, "baseline contains no captures")
    count, current = inspect_vault(root, hash_captures=True, show_paths=show_paths)
    require(originals.keys() <= current.keys(), "original capture missing")
    require(all(current[key] == digest for key, digest in originals.items()),
            "original capture changed")
    return count


def main():
    from default_vault import DEFAULT_VAULT
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="create a new private vault")
    init.add_argument("vault", type=Path)
    check = commands.add_parser("validate", help="check records, links and attachments")
    check.add_argument("vault", type=Path, nargs="?", default=DEFAULT_VAULT)
    check.add_argument("--baseline", type=Path, help="trusted earlier vault for capture comparison")
    check.add_argument("--private", action="store_true", help="audit ownership and permissions")
    check.add_argument("--show-paths", action="store_true",
                       help="include escaped relative record filenames in local errors")
    compare = commands.add_parser("compare", help="verify an exact copy of a stable source")
    compare.add_argument("source", type=Path)
    compare.add_argument("restored", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "init":
            initialize(args.vault)
            print("Valid vault (0 records)")
        elif args.command == "compare":
            compare_trees(args.source, args.restored)
            count = validate(args.restored)
            print(f"Validated copy ({count} records). Paths, bytes, owners, groups and modes match.")
        else:
            if args.private:
                inventory(args.vault, private=True)
            count = validate(args.vault, baseline=args.baseline, show_paths=args.show_paths)
            print(f"Valid vault ({count} records)")
            if args.private:
                print("Private ownership and mode checks passed.")
            if args.baseline is not None:
                print("All baseline captures match byte for byte.")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Vault error: {exc.strerror if isinstance(exc, OSError) else exc}\n")


if __name__ == "__main__":
    main()
