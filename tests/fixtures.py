"""Helpers to build a tiny synthetic Heptabase backup for tests."""
import json
import os

UUID = lambda n: f"00000000-0000-4000-8000-{n:012x}"
T = "2024-01-01T00:00:00.000Z"
BASE = {"createdTime": T, "lastEditedTime": T, "lastUsedTime": T,
        "createdBy": UUID(1), "spaceId": UUID(2)}


def pm(text):
    """One-paragraph ProseMirror doc, JSON-encoded like real backups."""
    return json.dumps({"type": "doc", "content": [
        {"type": "paragraph", "attrs": {"id": UUID(0xFFF)},
         "content": [{"type": "text", "text": text}]}]})


def write(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
