import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unicodedata

from tests.fixtures import UUID, BASE, pm, write
import hepta2obsidian

SAMPLE = "/Users/as535364/Downloads/heptabase-sanitized-sample"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONV = os.path.join(ROOT, "hepta2obsidian.py")


def _digest(vault):
    out = {}
    for dp, _, fs in os.walk(vault):
        for fn in sorted(fs):
            p = os.path.join(dp, fn)
            rel = unicodedata.normalize("NFC", os.path.relpath(p, vault))
            out[rel] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


def _build_canvas_backup(root):
    """Real-layout synthetic backup (folders at root, no markdown-export wrapper)."""
    write(root, "Card Library/卡片甲.md", "# 卡片甲\n\n內容\n")
    WB, WBC = UUID(0x10), UUID(0x11)
    C1, CT = UUID(0x20), UUID(0x21)
    IC1, ICT, IWB = UUID(0x30), UUID(0x31), UUID(0x32)
    SEC = UUID(0x40)
    data = {
        "whiteBoardList": [{**BASE, "id": WB, "name": "主板", "isTrashed": False},
                           {**BASE, "id": WBC, "name": "子板", "isTrashed": False}],
        "cardList": [{**BASE, "id": C1, "title": "卡片甲", "content": pm("x"), "isTrashed": False},
                     {**BASE, "id": CT, "title": "廢卡", "content": pm("y"), "isTrashed": True}],
        "cardInstances": [
            {**BASE, "id": IC1, "whiteboardId": WB, "cardId": C1,
             "x": 0, "y": 0, "width": 400, "height": 300, "color": "white"},
            {**BASE, "id": ICT, "whiteboardId": WB, "cardId": CT,
             "x": 500, "y": 0, "width": 400, "height": 300, "color": "white"}],
        "whiteboardInstances": [
            {**BASE, "id": IWB, "whiteboardId": WBC, "containerId": WB,
             "containerType": "whiteboard", "x": 0, "y": 500,
             "width": 640, "height": 418, "color": "white"}],
        "sections": [{**BASE, "id": SEC, "whiteboardId": WB, "title": "區",
                      "x": -50, "y": -50, "width": 1000, "height": 400, "color": "green"}],
        "connections": [
            {**BASE, "id": UUID(0x50), "whiteboardId": WB, "beginId": IC1, "endId": IWB,
             "beginObjectType": "cardInstance", "endObjectType": "whiteboardInstance",
             "beginPos": "right", "endPos": "left", "beginStyle": "none",
             "endStyle": "default", "color": "purple", "controlPoints": [],
             "description": pm("關聯")},
            {**BASE, "id": UUID(0x51), "whiteboardId": WB, "beginId": IC1, "endId": ICT,
             "beginPos": "right", "endPos": "left", "beginStyle": "none",
             "endStyle": "default", "color": "white", "controlPoints": [],
             "description": pm("")}],
        "files": [], "pdfCards": [], "pdfCardInstances": [], "mediaElements": [],
        "textElements": [], "tagList": [], "journalList": [], "insights": [],
        "highlightElements": [], "webCards": [],
    }
    with open(os.path.join(root, "All-Data.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)


class TestCanvasIntegration(unittest.TestCase):
    def test_canvas_file_group_edge_nested_trashed(self):
        backup = tempfile.mkdtemp()
        out = tempfile.mkdtemp(); shutil.rmtree(out)
        try:
            _build_canvas_backup(backup)
            self.assertEqual(hepta2obsidian.main([backup, "-o", out]), 0)
            cv = json.load(open(os.path.join(out, "Canvas", "主板.canvas"), encoding="utf-8"))
            by = {}
            for nd in cv["nodes"]:
                by.setdefault(nd["type"], []).append(nd)
            files = {n.get("file") for n in by.get("file", [])}
            self.assertIn("Notes/卡片甲.md", files)        # matched card -> file node
            self.assertIn("Canvas/子板.canvas", files)       # nested whiteboard
            self.assertEqual(len(by.get("group", [])), 1)    # section -> group
            self.assertEqual(cv["nodes"][0]["type"], "group")  # group first (underneath)
            self.assertEqual(len(cv["edges"]), 1)            # trashed-endpoint edge dropped
            e = cv["edges"][0]
            self.assertEqual(e["label"], "關聯")
            self.assertEqual(e["color"], "6")               # purple
            self.assertNotIn("toEnd", e)                    # default arrow omitted
            self.assertNotIn("fromEnd", e)                  # default none omitted
            fcard = next(n for n in by["file"] if n["file"] == "Notes/卡片甲.md")
            self.assertEqual((fcard["x"], fcard["y"], fcard["width"], fcard["height"]),
                             (0, 0, 400, 300))              # real geometry, not a grid
            self.assertTrue(os.path.exists(os.path.join(out, "Canvas", "子板.canvas")))
        finally:
            shutil.rmtree(backup, ignore_errors=True)
            shutil.rmtree(out, ignore_errors=True)


@unittest.skipUnless(os.path.isdir(SAMPLE), "sample backup not present")
class TestSampleIdempotency(unittest.TestCase):
    def test_idempotent_byte_for_byte(self):
        out = tempfile.mkdtemp()
        try:
            for _ in range(2):
                r = subprocess.run([sys.executable, CONV, SAMPLE, "-o", out],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
            first = _digest(out)
            subprocess.run([sys.executable, CONV, SAMPLE, "-o", out],
                           capture_output=True, text=True)
            self.assertEqual(first, _digest(out), "NOT byte-for-byte idempotent")
            names = set(first)
            self.assertTrue(any(n.startswith("Notes/") for n in names))
            self.assertTrue(any(n.endswith(".canvas") for n in names))
            self.assertFalse(any(n.startswith(".obsidian") for n in names))
        finally:
            shutil.rmtree(out, ignore_errors=True)


class TestTrashedExclusion(unittest.TestCase):
    def test_trashed_card_md_is_excluded(self):
        backup = tempfile.mkdtemp()
        out = tempfile.mkdtemp(); shutil.rmtree(out)
        try:
            write(backup, "Card Library/活卡.md", "# 活卡\n\nlive\n")
            write(backup, "Card Library/廢卡.md", "# 廢卡\n\ntrashed\n")
            data = {"cardList": [
                {**BASE, "id": UUID(1), "title": "活卡", "content": pm("a"), "isTrashed": False},
                {**BASE, "id": UUID(2), "title": "廢卡", "content": pm("b"), "isTrashed": True}]}
            with open(os.path.join(backup, "All-Data.json"), "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
            self.assertEqual(hepta2obsidian.main([backup, "-o", out]), 0)
            self.assertTrue(os.path.exists(os.path.join(out, "Notes", "活卡.md")))
            self.assertFalse(os.path.exists(os.path.join(out, "Notes", "廢卡.md")),
                             "trashed card must not be emitted")
        finally:
            shutil.rmtree(backup, ignore_errors=True)
            shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
