"""Translate disposable QMD fixture results into current vault citations."""
from hashlib import sha256

from integrity import check_path
from metadata import require
from retrieval import citation, documents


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
