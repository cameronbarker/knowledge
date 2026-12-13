"""Offline filesystem checks. Never run tools or hooks from a vault."""
import hashlib
import os
import stat

from metadata import require


def check_path(root):
    require(".." not in root.parts, "parent traversal forbidden")
    for part in (*reversed(root.parents), root):
        require(not part.is_symlink(), "symlink in vault path")


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
            "expected a regular file with a single link")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inventory(root, *, private=False):
    """Inspect all entries including Git metadata, without following links."""
    check_path(root)
    owner = root.stat().st_uid
    device = root.stat().st_dev
    pending = [root]
    entries = {}
    while pending:
        path = pending.pop()
        info = path.lstat()
        require(info.st_dev == device, "nested filesystem in vault")
        mode = stat.S_IMODE(info.st_mode)
        directory = stat.S_ISDIR(info.st_mode)
        if directory:
            pending.extend(path.iterdir())
        else:
            regular(path)
        if private:
            require(owner == os.geteuid() == info.st_uid, "unexpected owner")
            require(mode & 0o7077 == 0, "group, other or special permission bits set")
            require(mode & 0o400 and (not directory or mode & 0o100), "owner access missing")
        entries[path.relative_to(root)] = (directory, info.st_uid, info.st_gid, mode)
    return entries


def compare_trees(source, restored):
    check_path(source)
    check_path(restored)
    require(not source.samefile(restored), "choose an independent restored directory")
    for left, right in ((source, restored), (restored, source)):
        require(left.resolve() not in right.resolve().parents, "nested comparison roots")
    expected = inventory(source)
    actual = inventory(restored)
    require(expected.keys() == actual.keys(), "missing or extra paths")
    for name, attrs in expected.items():
        require(actual[name] == attrs, "type, owner, group or mode mismatch")
        if not attrs[0]:
            require(sha256(source / name) == sha256(restored / name), "file content mismatch")
