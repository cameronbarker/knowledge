"""Private QMD ranking over a fresh projection of active records."""
import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from hashlib import sha256

from integrity import check_path
from metadata import require
from retrieval import citation, documents, search


def projection(record, body):
    text = f"# {record['title']}\n{' '.join(record.get('tags', []))}\n{body}"
    digest = sha256((record["id"] + "\0" + text).encode()).hexdigest()
    return digest + ".md", text


def stage(root, destination):
    """Write only approved search fields to a new, trusted temporary directory."""
    check_path(destination)
    require(not destination.resolve().is_relative_to(root.resolve()), "stage outside vault")
    destination.mkdir(mode=0o700)
    for record, _, body in documents(root):
        name, text = projection(record, body)
        with (destination / name).open("x", encoding="utf-8") as stream:
            stream.write(text)


def resolve(root, hits):
    """QMD supplies ranking only. Never open paths or return text supplied by it."""
    require(isinstance(hits, list) and len(hits) <= 20, "invalid QMD results")
    current = {}
    for record, _, body in documents(root):
        name, _ = projection(record, body)
        current["qmd://general/" + name] = citation(record)
    results = []
    seen = set()
    for hit in hits:
        require(isinstance(hit, dict) and isinstance(hit.get("file"), str), "invalid QMD hit")
        # QMD 2.9 includes the named index in search results.
        uri = hit["file"].removesuffix("?index=fixture")
        require(uri in current, "stale or out-of-scope QMD result")
        if uri not in seen:
            results.append(current[uri])
            seen.add(uri)
    return results


async def query_mcp(command, options, searches):
    """Send query text through stdin, never process arguments."""
    proc = await asyncio.create_subprocess_exec(
        *command, "mcp", **options, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, limit=2**20)

    async def send(method, params, number=None):
        message = dict(jsonrpc="2.0", method=method, params=params)
        if number is not None:
            message["id"] = number
        proc.stdin.write(json.dumps(message).encode() + b"\n")
        await proc.stdin.drain()
        if number is not None:
            while line := await proc.stdout.readline():
                reply = json.loads(line)
                if reply.get("id") == number:
                    return reply["result"]
            raise ValueError("QMD closed the connection")

    try:
        await send("initialize", dict(protocolVersion="2025-06-18", capabilities={},
                                      clientInfo=dict(name="knowledge", version="1")), 1)
        await send("notifications/initialized", {})
        args = dict(searches=searches, collections=["general"], rerank=False, limit=20)
        result = await send("tools/call", dict(name="query", arguments=args), 2)
        require(not result.get("isError"), "QMD query failed")
        hits = result["structuredContent"]["results"]
        return [{"file": "qmd://" + hit["file"]} for hit in hits]
    finally:
        if proc.returncode is None:
            proc.kill()
        await proc.wait()


STOP_WORDS = set("a an and are as at be by did do does for from have how i in is it my of on "
                 "or the this to was what when where which who with you".split())


def keywords(text):
    terms = list(dict.fromkeys(re.findall(r"[^\W_]+", text.casefold())))
    return [word for word in terms if word not in STOP_WORDS] or terms


def rank(root, text, *, semantic=False):
    """Return None only when QMD is absent and no embedding model was requested."""
    executable = shutil.which("qmd")
    model = None
    if semantic:
        model = os.getenv("QMD_EMBED_MODEL") or str(Path(__file__).resolve().parent / ".models/embedding.gguf")
        require(Path(model).is_absolute() and Path(model).is_file(), "invalid embedding model")
    if not executable and not model:
        return None
    require(executable, "QMD unavailable")
    terms = keywords(text)
    if not terms:
        return []
    searches = [dict(type="lex", query=word[:128]) for word in terms[:9]]
    with tempfile.TemporaryDirectory(prefix="knowledge-qmd-") as folder:
        home = Path(folder)
        collection = home / "active"
        stage(root, collection)
        if not any(collection.iterdir()):
            return []
        env = dict(PATH=os.environ["PATH"], HOME=folder, XDG_CONFIG_HOME=str(home / "config"),
                   XDG_CACHE_HOME=str(home / "cache"), QMD_FORCE_CPU="1")
        if model:
            env["QMD_EMBED_MODEL"] = model
            searches.append(dict(type="vec", query=text[:1024]))
        options = dict(cwd=home, env=env, stderr=subprocess.DEVNULL)
        command = [executable, "--index", "knowledge"]

        def run(*args):
            subprocess.run([*command, *args], **options, check=True, timeout=120,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)

        try:
            run("collection", "add", str(collection), "--name", "general")
            if model:
                run("embed", "-c", "general")
            hits = asyncio.run(asyncio.wait_for(query_mcp(command, options, searches), 60))
        except (subprocess.SubprocessError, asyncio.TimeoutError, KeyError, TypeError,
                AttributeError, RecursionError) as exc:
            raise ValueError("QMD retrieval failed") from exc
        return resolve(root, hits)


def search_active(root, query, *, semantic=False):
    require(0 < len(query) <= 256, "invalid query length")
    ranked = rank(root, query, semantic=semantic)
    if ranked is None:
        return search(root, query, snippets=True)
    terms = set(keywords(query))
    wanted = {hit["id"]: hit for hit in ranked[:5]}
    for record, _, body in documents(root):
        if record["id"] in wanted:
            start = next((m.start() for m in re.finditer(r"[^\W_]+", body)
                          if m.group().casefold() in terms), 0)
            start = max(0, start - 80)
            wanted[record["id"]]["snippet"] = body[start:start + 320]
    return list(wanted.values())
