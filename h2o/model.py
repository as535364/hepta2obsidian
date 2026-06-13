"""Load a Heptabase backup: detect layout, index entities, mark trashed (SPEC §0.0)."""
import json
import os

MD_FOLDERS = ("Card Library", "Journal", "Highlight", "Insight",
              "Text Element", "Whiteboard")


def detect_markdown_root(backup_dir):
    """Real backup: md folders at root. Sample: under markdown-export/."""
    sub = os.path.join(backup_dir, "markdown-export")
    if os.path.isdir(sub):
        return sub
    return backup_dir


def _index(rows, key="id"):
    return {r[key]: r for r in rows if key in r}


class Model:
    def __init__(self, backup_dir, md_root, data):
        self.backup_dir = backup_dir
        self.md_root = md_root
        self.data = data
        self.cards = _index(data.get("cardList", []))
        self.whiteboards = _index(data.get("whiteBoardList", []))
        self.pdf_cards = _index(data.get("pdfCards", []))
        self.web_cards = _index(data.get("webCards", []))
        self.highlights = _index(data.get("highlightElements", []))
        self.files = _index(data.get("files", []))
        self.tags = _index(data.get("tagList", []))
        self.journals = {j["date"]: j for j in data.get("journalList", []) if "date" in j}
        self._trashed = {
            "card": {i for i, c in self.cards.items() if c.get("isTrashed")},
            "whiteboard": {i for i, w in self.whiteboards.items() if w.get("isTrashed")},
            "pdf": {i for i, p in self.pdf_cards.items() if p.get("isTrashed")},
            "highlight": {i for i, h in self.highlights.items() if h.get("isTrashed")},
        }

    def is_trashed(self, kind, oid):
        return oid in self._trashed.get(kind, ())

    def list(self, key):
        return self.data.get(key, []) or []


def load_backup(backup_dir):
    md_root = detect_markdown_root(backup_dir)
    with open(os.path.join(backup_dir, "All-Data.json"), encoding="utf-8-sig") as fh:
        data = json.load(fh)
    return Model(backup_dir, md_root, data)
