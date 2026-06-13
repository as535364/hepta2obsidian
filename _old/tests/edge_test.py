#!/usr/bin/env python3
"""Edge-case test for hepta2obsidian.

Builds a tiny synthetic Heptabase backup that exercises everything SCHEMA.md
warns about but the sanitized sample does not contain (CJK + fullwidth
punctuation + illegal chars in filenames, collision suffixes, degenerate and
over-long titles, NFD on-disk names, tag hierarchy, nested whiteboards,
trashed objects, text-element promotion), runs the converter on it twice, and
asserts the expected vault comes out — identically both times.

Usage:  python3 tests/edge_test.py
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import unicodedata
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))  # so `import hepta2obsidian` works from tests/
from hepta2obsidian import sanitize_tag, PROGRAMMING_TAG_MAP
CONVERTER = os.path.join(HERE, "..", "hepta2obsidian.py")
BACKUP = os.path.join(HERE, "edge-backup")
VAULT = os.path.join(HERE, "edge-vault")

UUID = lambda n: f"00000000-0000-4000-8000-{n:012x}"
T = "2024-01-01T00:00:00.000Z"


def pm(text):
    """One-paragraph ProseMirror doc, JSON-encoded like real backups."""
    return json.dumps({"type": "doc", "content": [
        {"type": "paragraph", "attrs": {"id": UUID(0xFFF)},
         "content": [{"type": "text", "text": text}]}]})


def build_backup():
    shutil.rmtree(BACKUP, ignore_errors=True)
    ex = os.path.join(BACKUP, "markdown-export")
    for d in ("Card Library", "Journal", "Highlight", "Insight",
              "Text Element", "Whiteboard", "Whiteboard/主白板-assets"):
        os.makedirs(os.path.join(ex, d))

    def w(rel, text):
        with open(os.path.join(ex, rel), "w", encoding="utf-8") as fh:
            fh.write(text)

    long_title = "超長標題" * 30  # 360 bytes utf-8 -> must be truncated
    # Heptabase already capped the exported filename; simulate a 200-byte cap
    long_stem = long_title.encode("utf-8")[:198].decode("utf-8", "ignore")

    # --- Card Library -----------------------------------------------------
    # NFD on disk (as macOS would store it), NFC inside link strings
    nfd_name = unicodedata.normalize("NFD", "ポインタの基礎")
    w(f"Card Library/{nfd_name}.md", "# ポインタの基礎\n\n内容です。\n")
    w("Card Library/動態規劃：從零到一？.md",
      "# 動態規劃：從零到一？\n\n"
      "連到 [同名卡片.md](../Card%20Library/%E5%90%8C%E5%90%8D%E5%8D%A1%E7%89%87.md) 和 "
      "[同名卡片 1.md](../Card%20Library/%E5%90%8C%E5%90%8D%E5%8D%A1%E7%89%87%201.md)。\n\n"
      "嵌入圖片:\n\n![[../Card Library/圖（一）.png]]\n\n"
      "連到浮動文字 [浮動文字第一行.md](../Text%20Element/%E6%B5%AE%E5%8B%95%E6%96%87%E5%AD%97%E7%AC%AC%E4%B8%80%E8%A1%8C.md)\n")
    w("Card Library/同名卡片.md", "# 同名卡片\n\n第一個。\n")
    w("Card Library/同名卡片 1.md", "# 同名卡片\n\n第二個(Heptabase 碰撞後綴)。\n")
    w("Card Library/A|B #tag [x].md",
      "---\ntags:\n  - 演算法\n---\n# A|B #tag [x]\n\nObsidian-illegal chars in the filename.\n")
    w(f"Card Library/{long_stem}.md", f"# {long_title}\n\n長標題卡片。\n")
    w("Card Library/已刪除卡片.md", "# 已刪除卡片\n\nisTrashed -> must NOT be converted.\n")
    # real backup: book/course name used as a space-containing CJK tag, and a
    # title whose [] are markdown-escaped on export (\[ \]) + fullwidth parens
    w("Card Library/[為你自己學 Rust] 切片（Slice） 卡片前段.md",
      "---\ntags:\n  - 為你自己學 Rust\n---\n"
      "# \\[為你自己學 Rust\\] 切片（Slice） 卡片前段\n\n切片內容。\n")
    # programming-language tags: C++ is in PROGRAMMING_TAG_MAP (-> cpp); the
    # second tag has a blocked ASCII char (&) and is NOT mapped -> must warn
    w("Card Library/技術筆記.md",
      "---\ntags:\n  - C++\n  - 資料&演算法\n---\n# 技術筆記\n\n內容。\n")
    with open(os.path.join(ex, "Card Library/圖（一）.png"), "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\nfakepng")

    # --- Journal / Highlight / Insight / Text Element ----------------------
    w("Journal/2025-03-05.md",
      "[動態規劃：從零到一？.md](../Card%20Library/%E5%8B%95%E6%85%8B%E8%A6%8F%E5%8A%83%EF%BC%9A%E5%BE%9E%E9%9B%B6%E5%88%B0%E4%B8%80%EF%BC%9F.md)\n\n"
      "[ポインタの基礎.md](../Card%20Library/%E3%83%9D%E3%82%A4%E3%83%B3%E3%82%BF%E3%81%AE%E5%9F%BA%E7%A4%8E.md)\n\n"
      "[A|B #tag [x].md](../Card%20Library/A%7CB%20%23tag%20%5Bx%5D.md)\n\n"
      "![[../Highlight/來源文件 → 重點：第一段.md]]\n\n"
      f"[\\[為你自己學 Rust\\] 切片（Slice） 卡片前段.md]"
      f"(../Card%20Library/{quote('[為你自己學 Rust] 切片（Slice） 卡片前段.md')})\n")
    w("Highlight/來源文件 → 重點：第一段.md",
      "# Highlight\n\n重點:第一段\n\n# Note\n\n筆記內容\n")
    w("Insight/洞見句子.md", "洞見句子。\n")
    w("Text Element/浮動文字第一行.md", "浮動文字第一行\n\n第二段。\n")
    w("Text Element/沒人連的浮動文字.md", "沒人連的浮動文字\n")

    # --- Whiteboard (md side) ----------------------------------------------
    w("Whiteboard/主白板.md",
      "# Note Cards\n\n[同名卡片.md](../Card%20Library/%E5%90%8C%E5%90%8D%E5%8D%A1%E7%89%87.md)\n\n"
      "# PDF Cards\n# Highlights\n# Text Elements\n# Insights\n\n# Images\n\n"
      "![[主白板-assets/白板圖.png]]\n\n# Videos\n# Audios\n# Mindmaps\n")
    w("Whiteboard/子白板.md",
      "# Note Cards\n# PDF Cards\n# Highlights\n# Text Elements\n# Insights\n# Images\n# Videos\n# Audios\n# Mindmaps\n")
    with open(os.path.join(ex, "Whiteboard/主白板-assets/白板圖.png"), "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\nfakepng2")

    # --- All-Data.json ------------------------------------------------------
    base = {"createdTime": T, "lastEditedTime": T, "lastUsedTime": T,
            "createdBy": UUID(1), "spaceId": UUID(2)}
    WB, WB_CHILD = UUID(0x10), UUID(0x11)
    C_DUP1, C_DUP2, C_DP, C_TRASH, C_LONG, C_RUST = (UUID(n) for n in range(0x20, 0x26))
    (I_DUP1, I_DUP2, I_DP, I_TRASH, I_TE, I_MEDIA, I_WBI, I_RUST) = (UUID(n) for n in range(0x30, 0x38))
    TAG_CS, TAG_ALGO = UUID(0x40), UUID(0x41)
    F_IMG = UUID(0x50)
    SEC = UUID(0x60)

    data = {
        "VERSION": "1.98.1", "DB_SCHEMA_VERSION": 130, "SCHEMA_VERSIONS": {},
        "ACCOUNT_ID": UUID(1),
        "whiteBoardList": [
            {**base, "id": WB, "name": "主白板", "isTrashed": False},
            {**base, "id": WB_CHILD, "name": "子白板", "isTrashed": False},
        ],
        "cardList": [
            {**base, "id": C_DUP1, "title": "同名卡片", "content": pm("第一個。"), "isTrashed": False},
            {**base, "id": C_DUP2, "title": "同名卡片", "content": pm("第二個(Heptabase 碰撞後綴)。"), "isTrashed": False},
            {**base, "id": C_DP, "title": "動態規劃:從零到一?",  # halfwidth in DB, fullwidth on disk
             "content": pm("內容"), "isTrashed": False},
            {**base, "id": C_TRASH, "title": "已刪除卡片", "content": pm("trashed"), "isTrashed": True},
            {**base, "id": C_LONG, "title": "超長標題" * 30, "content": pm("長"), "isTrashed": False},
            {**base, "id": C_RUST, "title": "[為你自己學 Rust] 切片（Slice） 卡片前段",
             "content": pm("切片內容。"), "isTrashed": False},
        ],
        "cardInstances": [
            {**base, "id": I_DUP1, "whiteboardId": WB, "cardId": C_DUP1,
             "x": 0, "y": 0, "width": 400, "height": 300, "color": "blue"},
            {**base, "id": I_DUP2, "whiteboardId": WB, "cardId": C_DUP2,
             "x": 500, "y": 0, "width": 400, "height": 300, "color": "white"},
            {**base, "id": I_DP, "whiteboardId": WB, "cardId": C_DP,
             "x": 1000, "y": 0, "width": 400, "height": 300, "color": "red"},
            {**base, "id": I_TRASH, "whiteboardId": WB, "cardId": C_TRASH,
             "x": 1500, "y": 0, "width": 400, "height": 300, "color": "white"},
            {**base, "id": I_RUST, "whiteboardId": WB, "cardId": C_RUST,
             "x": 0, "y": 1000, "width": 400, "height": 300, "color": "white"},
        ],
        "textElements": [
            {**base, "id": I_TE, "whiteboardId": WB, "content": pm("沒人連的浮動文字"),
             "x": 0, "y": 500, "width": 300, "height": 80, "color": "white"},
        ],
        "mediaElements": [
            {**base, "id": I_MEDIA, "whiteboardId": WB, "type": "image", "fileId": F_IMG,
             "link": None, "x": 400, "y": 500, "width": 300, "height": 300, "color": "white"},
        ],
        "whiteboardInstances": [
            {**base, "id": I_WBI, "whiteboardId": WB_CHILD, "containerId": WB,
             "containerType": "whiteboard", "isChild": True,
             "x": 800, "y": 500, "width": 640, "height": 418, "color": "white"},
        ],
        "sections": [
            {**base, "id": SEC, "whiteboardId": WB, "title": "區段:演算法",
             "x": -50, "y": -50, "width": 2000, "height": 450, "color": "green"},
        ],
        "sectionObjectRelations": [
            {**base, "sectionId": SEC, "objectId": I_DUP1, "objectType": "cardInstance"},
        ],
        "connections": [
            {**base, "id": UUID(0x70), "whiteboardId": WB, "type": "curve", "color": "purple",
             "lineStyle": "regular", "lineThickness": 3, "controlPoints": [],
             "beginId": I_DUP1, "endId": I_DUP2, "beginObjectType": "cardInstance",
             "endObjectType": "cardInstance", "beginPos": "right", "endPos": "left",
             "beginStyle": "none", "endStyle": "default", "description": pm("關聯")},
            # endpoint missing (trashed instance is skipped) -> edge dropped
            {**base, "id": UUID(0x71), "whiteboardId": WB, "type": "curve", "color": "white",
             "lineStyle": "regular", "lineThickness": 3, "controlPoints": [],
             "beginId": I_DP, "endId": I_TRASH, "beginObjectType": "cardInstance",
             "endObjectType": "cardInstance", "beginPos": "right", "endPos": "left",
             "beginStyle": "none", "endStyle": "default", "description": pm("")},
        ],
        "tagList": [
            {**base, "id": TAG_CS, "name": "CS", "parentTagId": None, "order": 0, "isFolded": False},
            {**base, "id": TAG_ALGO, "name": "演算法", "parentTagId": TAG_CS, "order": 1, "isFolded": False},
        ],
        "cardTagList": [],
        "journalList": [{**base, "date": "2025-03-05", "content": pm("journal")}],
        "insights": [], "files": [
            {**base, "id": F_IMG, "name": "白板圖.png", "type": "image/png",
             "size": 16, "category": "user", "metadata": None},
        ],
        "pdfCards": [], "webCards": [], "highlightElements": [],
        "mediaCards": [], "mediaCardInstances": [], "highlightElementInstances": [],
        "webCardInstances": [], "insightInstances": [], "journalInstances": [],
        "pdfCardInstances": [],
    }
    with open(os.path.join(BACKUP, "All-Data.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)


def run_converter():
    shutil.rmtree(VAULT, ignore_errors=True)
    res = subprocess.run([sys.executable, CONVERTER, BACKUP, "-o", VAULT, "--verbose"],
                         capture_output=True, text=True)
    print(res.stdout)
    if res.returncode != 0:
        print(res.stderr, file=sys.stderr)
        sys.exit(f"converter failed: rc={res.returncode}")
    return res.stdout


def tree_digest():
    digest = {}
    for dirpath, _, files in os.walk(VAULT):
        for fn in sorted(files):
            p = os.path.join(dirpath, fn)
            rel = unicodedata.normalize("NFC", os.path.relpath(p, VAULT))
            with open(p, "rb") as fh:
                digest[rel] = hashlib.sha256(fh.read()).hexdigest()
    return digest


def main():
    build_backup()
    report_out = run_converter()
    first = tree_digest()
    run_converter()  # idempotency: identical bytes on re-run
    assert first == tree_digest(), "NOT idempotent: re-run produced different output"

    names = set(first)
    def has(p): assert unicodedata.normalize("NFC", p) in names, f"missing in vault: {p}\n{sorted(names)}"
    def absent(p): assert unicodedata.normalize("NFC", p) not in names, f"should not exist: {p}"

    # sanitization: illegal chars -> fullwidth lookalikes
    has("Notes/A｜B ＃tag 【x】.md")
    # CJK fullwidth punctuation and NFD-on-disk names survive (NFC in vault)
    has("Notes/動態規劃：從零到一？.md")
    has("Notes/ポインタの基礎.md")
    has("Notes/同名卡片.md"); has("Notes/同名卡片 1.md")
    has("References/來源文件 → 重點：第一段.md")
    has("Inbox/洞見句子.md")
    has("Inbox/浮動文字第一行.md")          # promoted: a card links to it
    absent("Inbox/沒人連的浮動文字.md")      # inlined into canvas only
    has("Canvas/主白板.canvas"); has("Canvas/子白板.canvas")
    has("Attachments/圖（一）.png"); has("Attachments/白板圖.png")
    absent("Notes/已刪除卡片.md")            # trashed in JSON -> skipped
    # long stem: capped under 200 utf-8 bytes
    long_stems = [n for n in names if "超長標題" in n]
    assert long_stems and all(
        len(os.path.splitext(os.path.basename(n))[0].encode()) <= 200 for n in long_stems), long_stems

    # link rewriting inside a converted card
    dp = open(os.path.join(VAULT, "Notes/動態規劃：從零到一？.md"), encoding="utf-8").read()
    assert "[[同名卡片]]" in dp and "[[同名卡片 1]]" in dp, dp
    assert "![[圖（一）.png]]" in dp, dp
    assert "[[浮動文字第一行]]" in dp, dp
    jr = open(os.path.join(VAULT, "Journal/2025-03-05.md"), encoding="utf-8").read()
    assert "[[ポインタの基礎]]" in jr, jr                      # NFD on disk, NFC in link
    assert "[[A｜B ＃tag 【x】|A|B #tag [x]]]" in jr or "[[A｜B ＃tag 【x】]]" in jr, jr
    assert "![[來源文件 → 重點：第一段]]" in jr, jr

    # tag hierarchy -> nested tags
    ab = open(os.path.join(VAULT, "Notes/A｜B ＃tag 【x】.md"), encoding="utf-8").read()
    assert "- CS/演算法" in ab, ab

    # real-world card: space-containing CJK tag + markdown-escaped [] in title
    has("Notes/【為你自己學 Rust】 切片（Slice） 卡片前段.md")
    rust = open(os.path.join(VAULT, "Notes/【為你自己學 Rust】 切片（Slice） 卡片前段.md"),
                encoding="utf-8").read()
    assert "  - 為你自己學Rust\n" in rust, rust          # spaces removed: single valid tag, CJK kept
    assert "  - 為你自己學 Rust\n" not in rust, "tag space not sanitized -> Obsidian would split it"
    assert "# \\[為你自己學 Rust\\] 切片（Slice） 卡片前段" in rust, rust  # heading kept verbatim (space ok there)
    jr2 = open(os.path.join(VAULT, "Journal/2025-03-05.md"), encoding="utf-8").read()
    # escaped-bracket link text -> clean wikilink, no spurious alias
    assert "[[【為你自己學 Rust】 切片（Slice） 卡片前段]]" in jr2, jr2

    # tag policy: spaces removed; blocked ASCII dropped by sanitize_tag; known
    # programming languages mapped to clean forms; unmapped blocked tags warned
    assert sanitize_tag("為你自己學 Rust") == "為你自己學Rust"   # space removed (user policy)
    assert sanitize_tag("物件導向(OOP)") == "物件導向OOP"        # blocked ASCII dropped
    assert sanitize_tag("前端/React") == "前端/React"           # nested slash kept
    assert sanitize_tag("機器學習") == "機器學習"                # CJK untouched
    assert PROGRAMMING_TAG_MAP["c++"] == "cpp" and PROGRAMMING_TAG_MAP["c#"] == "csharp"
    tech = open(os.path.join(VAULT, "Notes/技術筆記.md"), encoding="utf-8").read()
    assert "  - cpp\n" in tech, tech                  # C++ mapped via PROGRAMMING_TAG_MAP
    assert "  - 資料演算法\n" in tech, tech            # & stripped (not in map)
    # the unmapped blocked tag must surface as a warning in the report output
    assert "WARNING" in report_out and "資料&演算法" in report_out, report_out

    # canvas: matched file nodes (incl. collision pair + halfwidth/fullwidth
    # title mismatch via the loose matcher), trashed skipped, edges correct
    cv = json.load(open(os.path.join(VAULT, "Canvas/主白板.canvas"), encoding="utf-8"))
    by_type = {}
    for n in cv["nodes"]:
        by_type.setdefault(n["type"], []).append(n)
    files = {n["file"] for n in by_type.get("file", [])}
    assert "Notes/同名卡片.md" in files and "Notes/同名卡片 1.md" in files, files
    assert "Notes/動態規劃：從零到一？.md" in files, files     # loose match worked
    assert "Attachments/白板圖.png" in files, files            # media via fileId
    assert "Canvas/子白板.canvas" in files, files               # nested whiteboard
    assert "Notes/【為你自己學 Rust】 切片（Slice） 卡片前段.md" in files, files  # matched despite [] -> 【】
    assert len(by_type.get("group", [])) == 1
    assert len(by_type.get("text", [])) == 1                   # the inlined text element
    assert "沒人連的浮動文字" in by_type["text"][0]["text"]
    ids = {n["id"] for n in cv["nodes"]}
    assert len(cv["edges"]) == 1, cv["edges"]                  # trashed endpoint dropped
    e = cv["edges"][0]
    assert e["fromSide"] == "right" and e["toSide"] == "left"
    # endStyle "default" = arrow = canvas default -> toEnd omitted;
    # beginStyle "none" = canvas default for fromEnd -> omitted as well
    assert e["label"] == "關聯" and e["color"] == "6"
    assert "toEnd" not in e and "fromEnd" not in e
    assert e["fromNode"] in ids and e["toNode"] in ids

    print("edge_test: ALL ASSERTIONS PASSED")


if __name__ == "__main__":
    main()
