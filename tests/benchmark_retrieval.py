"""Small deterministic keyword benchmark. All records and queries are synthetic."""
import json
import shutil
import tempfile
from pathlib import Path

from retrieval import search
from vault import initialize

NOTES = {
    "garden": ("Garden schedule", "Water the seedlings every Tuesday."),
    "pump": ("Garden pump", "Replace the filter before watering seedlings."),
    "bike": ("Bike inspection", "Check the tire pressure before the Tuesday ride."),
    "paint": ("Workshop paint", "Use blue paint for the workshop shelves."),
}
CASES = [
    ("garden schedule", "garden"),
    ("tire pressure", "bike"),
    ("pump filter", "pump"),
    ("blue box", "sample-knowledge"),
    ("box label", "sample-task"),
    ("workshop blue", "paint"),
    ("seedlings Tuesday", "garden"),
    ("bike", "bike"),
]


def benchmark():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "general"
        initialize(root)
        shutil.copytree(Path(__file__).parent / "fixtures", root, dirs_exist_ok=True)
        template = (root / "knowledge/sample.md").read_text()
        for key, (title, body) in NOTES.items():
            original = (root / "inbox/sample.md").read_text().split("attachment:")[0]
            original = original.replace("sample-inbox", "source-" + key)
            (root / "inbox" / (key + ".md")).write_text(original + "---\n" + body)
            record = template.replace("sample-knowledge", key).replace("Synthetic knowledge", title)
            record = record.replace("sample-inbox", "source-" + key)
            record = record.replace("The sample box is blue.", body)
            (root / "knowledge" / (key + ".md")).write_text(record)
        correct = sum([hit["id"] for hit in search(root, query, 1)] == [expected]
                      for query, expected in CASES)
        return {"queries": len(CASES), "correct_at_1": correct,
                "unrelated_hits": len(search(root, "glacier")),
                "synonym_only_hits": len(search(root, "bicycle"))}


if __name__ == "__main__":
    result = benchmark()
    print(json.dumps(result, indent=2))
    if result["correct_at_1"] != result["queries"] or result["unrelated_hits"]:
        raise SystemExit(1)
