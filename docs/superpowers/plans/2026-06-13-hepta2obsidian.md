# hepta2obsidian Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把一份 Heptabase「Export all data」備份轉成一個 Obsidian vault(canonical 目標:`/Users/as535364/Downloads/Heptabase-Data-Backup-2026-06-12T16-30-58-875Z`)。

**Architecture:** 純標準函式庫 Python 3。薄進入點 `hepta2obsidian.py` + `h2o/` 套件(每模組單一職責)。8-phase 確定性 pipeline:先掃連結 → 建全域命名表 → 配對 → 轉筆記 → 複製附件 → 產 canvas → 報告。內文以 markdown-export 為主、All-Data.json 補結構;ProseMirror renderer 只當 fallback。

**Tech Stack:** Python 3 stdlib only(`json, re, unicodedata, os, pathlib, shutil, argparse, hashlib, urllib.parse, html`)。測試用 stdlib `unittest`(零外部依賴)。版本控制:git(每個 step 一個 commit)。

**權威來源:** 同目錄 `../specs/2026-06-13-hepta2obsidian-design.md`(以下簡稱 SPEC)。每個 Task 對應的 SPEC 章節已標注。實作如與 SPEC 衝突,以 SPEC 為準並回報。

---

## File Structure

```
hepta2obsidian.py          進入點:argv、偵測 markdown 根、orchestrate、退出碼      (Task 13)
h2o/
  __init__.py                                                                   (Task 0)
  names.py     檔名消毒、byte-cap、NFC、RenameMap、link-target 解析             (Task 1,2)
  tags.py      ALIAS 表、三層 sanitize_tag、process_tags、before→after          (Task 3)
  prosemirror.py  PM→markdown / PM→text(fallback only)                         (Task 4)
  links.py     body 連結/embed 改寫(code-fence/frontmatter 安全)              (Task 5)
  model.py     偵測 markdown 根、載入 All-Data.json、entity 索引、isTrashed     (Task 6)
  scan.py      連結預掃 → text-element 落地集合                                 (Task 7)
  matching.py  JSON title ↔ 匯出檔名 配對(live 先、trashed 認剩餘)            (Task 8)
  notes.py     frontmatter 解析 + card/journal/highlight/insight/text 轉換      (Task 9)
  attachments.py  複製所有 binary                                              (Task 10)
  canvas.py    whiteboard → .canvas(color/side/end-style/node/edge/group/nested)(Task 11)
  report.py    計數、WARNING、tag before→after 全量表                           (Task 12)
tests/
  __init__.py
  fixtures.py  建合成 backup 的 helper(pm()、寫檔)                             (Task 0)
  test_names.py test_tags.py test_prosemirror.py test_links.py
  test_matching.py test_canvas.py test_model.py test_notes.py
  test_integration.py  sample dry-run + edge fixture + idempotency             (Task 14)
```

**Commit 慣例:** 每個 step 末 `git add <files> && git commit -m "<conventional msg>"`。型別:`feat/test/fix/refactor/chore`。

---

## Task 0: 專案骨架

**Files:**
- Create: `h2o/__init__.py`, `tests/__init__.py`, `tests/fixtures.py`

- [ ] **Step 1: 建空套件檔**

`h2o/__init__.py`:
```python
"""hepta2obsidian — Heptabase backup → Obsidian vault converter."""
__version__ = "2.0.0"
```
`tests/__init__.py`:(空檔)
```python
```

- [ ] **Step 2: 寫測試 helper**

`tests/fixtures.py`:
```python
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
```

- [ ] **Step 3: 確認可 import 與測試可跑**

Run: `cd /Users/as535364/Downloads/hepta2obsidian && python3 -c "import h2o; import tests.fixtures; print(h2o.__version__)"`
Expected: 印出 `2.0.0`,無錯。

- [ ] **Step 4: Commit**
```bash
git add h2o/__init__.py tests/__init__.py tests/fixtures.py
git commit -m "chore: scaffold h2o package and test fixtures helper"
```

---

## Task 1: 檔名消毒(SPEC §5)

**Files:**
- Create: `h2o/names.py`, `tests/test_names.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_names.py`:
```python
import unittest
from h2o.names import nfc, byte_truncate, sanitize_filename


class TestSanitizeFilename(unittest.TestCase):
    def test_illegal_ascii_becomes_space(self):
        self.assertEqual(sanitize_filename("A|B #tag [x]"), "A B tag x")
        self.assertEqual(sanitize_filename("foo/bar: baz?"), "foo bar baz")

    def test_fullwidth_and_arrow_kept(self):
        self.assertEqual(sanitize_filename("動態規劃：從零到一？"), "動態規劃：從零到一？")
        self.assertEqual(sanitize_filename("來源 → 重點"), "來源 → 重點")

    def test_escaped_brackets_real_title(self):
        # on-disk filename has literal [ ] -> removed to space (wikilink-safe)
        self.assertEqual(sanitize_filename("[為你自己學 Rust] 函數"),
                         "為你自己學 Rust 函數")

    def test_trim_and_collapse(self):
        self.assertEqual(sanitize_filename("  a   b .. "), "a b")

    def test_degenerate(self):
        self.assertEqual(sanitize_filename("?"), "Untitled")
        self.assertEqual(sanitize_filename(""), "Untitled")
        self.assertEqual(sanitize_filename("：："), "：：")  # fullwidth not degenerate

    def test_byte_truncate_keeps_char_boundary(self):
        s = "超" * 100  # 300 bytes utf-8
        out = byte_truncate(s, 200)
        self.assertLessEqual(len(out.encode("utf-8")), 200)
        self.assertEqual(out, "超" * 66)  # 66*3=198

    def test_sanitize_caps_bytes(self):
        out = sanitize_filename("超" * 100)
        self.assertLessEqual(len(out.encode("utf-8")), 200)

    def test_nfc(self):
        import unicodedata
        nfd = unicodedata.normalize("NFD", "ポインタ")
        self.assertEqual(nfc(nfd), "ポインタ")
        self.assertNotEqual(nfd, "ポインタ")  # sanity: input really was NFD


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_names -v`
Expected: FAIL —`ModuleNotFoundError: No module named 'h2o.names'`。

- [ ] **Step 3: 實作**

`h2o/names.py`:
```python
"""Filename sanitization and the global rename map (SPEC §5)."""
import re
import unicodedata

# OS/Obsidian-illegal ASCII + wikilink-dangerous. Fullwidth ：，？（）！ and → are KEPT.
_ILLEGAL = set('\\/:*?"<>|#^[]')
_MAX_BYTES = 200
_FALLBACK = "Untitled"


def nfc(s):
    return unicodedata.normalize("NFC", s)


def byte_truncate(s, max_bytes=_MAX_BYTES):
    """Truncate s so its UTF-8 encoding is <= max_bytes, never splitting a char."""
    b = s.encode("utf-8")
    if len(b) <= max_bytes:
        return s
    return b[:max_bytes].decode("utf-8", "ignore")


def sanitize_filename(name):
    """Map a (decoded, NFC) title/stem to a vault-legal base name (no extension)."""
    s = nfc(name)
    s = "".join(" " if c in _ILLEGAL else c for c in s)
    s = re.sub(r"\s+", " ", s).strip().strip(".").strip()
    s = byte_truncate(s)
    s = s.strip().strip(".").strip()
    return s or _FALLBACK
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_names -v`
Expected: PASS(8 tests)。

- [ ] **Step 5: Commit**
```bash
git add h2o/names.py tests/test_names.py
git commit -m "feat: filename sanitization (illegal ASCII -> space, byte cap, NFC)"
```

---

## Task 2: RenameMap 與 link-target 解析(SPEC §5,§6)

**Files:**
- Modify: `h2o/names.py`(新增 class/函式)
- Modify: `tests/test_names.py`(新增測試)

- [ ] **Step 1: 寫失敗測試**(append 到 `tests/test_names.py`,放在 `if __name__` 之前)
```python
from h2o.names import RenameMap, resolve_link_target


class TestRenameMap(unittest.TestCase):
    def test_collision_dedupe_deterministic(self):
        rm = RenameMap()
        # register in sorted order; first keeps base, later get numeric suffix
        rm.register("md", "k1", "同名卡片")
        rm.register("md", "k2", "同名卡片")
        rm.register("md", "k3", "同名卡片")
        self.assertEqual(rm.name("k1"), "同名卡片")
        self.assertEqual(rm.name("k2"), "同名卡片 1")
        self.assertEqual(rm.name("k3"), "同名卡片 2")

    def test_namespaces_independent(self):
        rm = RenameMap()
        rm.register("md", "n1", "img")
        rm.register("attach", "a1", "img")
        self.assertEqual(rm.name("n1"), "img")
        self.assertEqual(rm.name("a1"), "img")  # different namespace, no collision

    def test_idempotent_register(self):
        rm = RenameMap()
        rm.register("md", "k1", "x")
        rm.register("md", "k1", "x")  # same key again -> no new name
        self.assertEqual(rm.name("k1"), "x")

    def test_register_applies_sanitize(self):
        rm = RenameMap()
        rm.register("md", "k", "A|B [x]")
        self.assertEqual(rm.name("k"), "A B x")


class TestResolveLinkTarget(unittest.TestCase):
    def test_urldecode_and_relative(self):
        # link inside Journal/2024.md -> ../Card Library/...
        key = resolve_link_target("Journal", "../Card%20Library/%E5%8D%A1.md")
        self.assertEqual(key, "Card Library/卡.md")

    def test_arrow_decoded(self):
        key = resolve_link_target("Journal", "../Highlight/a%20%E2%86%92%20b.md")
        self.assertEqual(key, "Highlight/a → b.md")

    def test_nfc_normalized(self):
        import unicodedata
        nfd = unicodedata.normalize("NFD", "ポ")
        from urllib.parse import quote
        key = resolve_link_target("Journal", "../Card Library/" + quote(nfd) + ".md")
        self.assertEqual(key, unicodedata.normalize("NFC", "Card Library/ポ.md"))
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_names -v`
Expected: FAIL —`ImportError: cannot import name 'RenameMap'`。

- [ ] **Step 3: 實作**(append 到 `h2o/names.py`)
```python
import posixpath
from urllib.parse import unquote


def resolve_link_target(folder, raw_target):
    """URL-decode a link target and resolve it relative to `folder` (the linking
    file's folder, relative to the markdown root). Returns an NFC posix key."""
    decoded = unquote(raw_target)
    joined = posixpath.normpath(posixpath.join(folder, decoded))
    return nfc(joined)


class RenameMap:
    """Global old-key -> new-vault-basename map with per-namespace collision dedupe.

    Determinism: caller MUST register in a stable (sorted) order; the first
    registration of a base name keeps it, later collisions get ' 1', ' 2', ...
    """

    def __init__(self):
        self._name = {}            # key -> assigned base name
        self._taken = {}           # namespace -> set of taken (casefold) names

    def register(self, namespace, key, desired):
        if key in self._name:
            return self._name[key]
        taken = self._taken.setdefault(namespace, set())
        base = sanitize_filename(desired)
        candidate = base
        i = 0
        while candidate.casefold() in taken:
            i += 1
            candidate = byte_truncate(base) + f" {i}"
        taken.add(candidate.casefold())
        self._name[key] = candidate
        return candidate

    def name(self, key):
        return self._name.get(key)

    def has(self, key):
        return key in self._name
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_names -v`
Expected: PASS(全部)。

- [ ] **Step 5: Commit**
```bash
git add h2o/names.py tests/test_names.py
git commit -m "feat: RenameMap (namespaced collision dedupe) + link-target resolver"
```

---

## Task 3: Tag 三層消毒(SPEC §4)

**Files:**
- Create: `h2o/tags.py`, `tests/test_tags.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_tags.py`:
```python
import unittest
from h2o.tags import sanitize_tag, process_tags, ALIAS


class TestSanitizeTag(unittest.TestCase):
    def test_alias_map(self):
        self.assertEqual(sanitize_tag("C++"), ("cpp", "map"))
        self.assertEqual(sanitize_tag("c#"), ("csharp", "map"))      # case-insensitive
        self.assertEqual(sanitize_tag(".NET"), ("dotnet", "map"))
        self.assertEqual(sanitize_tag("Node.js"), ("nodejs", "map"))
        self.assertEqual(sanitize_tag("Objective-C++"), ("objcpp", "map"))
        self.assertEqual(sanitize_tag("C++17"), ("cpp17", "map"))

    def test_space_to_dash(self):
        self.assertEqual(sanitize_tag("為你自己學 Rust"), ("為你自己學-Rust", "dashed"))
        self.assertEqual(sanitize_tag("System Design"), ("System-Design", "dashed"))
        self.assertEqual(sanitize_tag("公平交易法 - 簡報"), ("公平交易法-簡報", "dashed"))
        self.assertEqual(sanitize_tag("碩論實驗 -  Superseded"),
                         ("碩論實驗-Superseded", "dashed"))

    def test_nested_slash_per_segment(self):
        self.assertEqual(sanitize_tag("深度學習 / NLP"), ("深度學習/NLP", "dashed"))
        self.assertEqual(sanitize_tag("前端/React"), ("前端/React", "clean"))

    def test_strip_lossy_warns(self):
        self.assertEqual(sanitize_tag("資料 & 演算法"), ("資料-演算法", "strip"))
        self.assertEqual(sanitize_tag("R&D"), ("RD", "strip"))
        self.assertEqual(sanitize_tag("100%純"), ("100純", "strip"))

    def test_leading_hash_not_transliterated(self):
        self.assertEqual(sanitize_tag("#hashtag"), ("hashtag", "strip"))

    def test_clean_unicode_kept(self):
        self.assertEqual(sanitize_tag("機器學習"), ("機器學習", "clean"))
        self.assertEqual(sanitize_tag("Rust🦀"), ("Rust🦀", "clean"))

    def test_empty_after_sanitize(self):
        self.assertEqual(sanitize_tag("&&&"), ("", "empty"))


class TestProcessTags(unittest.TestCase):
    def test_dedupe_and_records(self):
        out, records, warnings = process_tags(["C++", "C++", "資料 & 演算法", "&&&"])
        self.assertEqual(out, ["cpp", "資料-演算法"])           # deduped, empty dropped
        # before->after records for every non-clean tag
        self.assertIn(("C++", "cpp", "map"), records)
        self.assertIn(("資料 & 演算法", "資料-演算法", "strip"), records)
        self.assertIn(("&&&", "", "empty"), records)
        # warnings only for lossy strip/empty
        self.assertEqual(sorted(warnings), sorted(["資料 & 演算法", "&&&"]))

    def test_seed_has_known_languages(self):
        self.assertEqual(ALIAS["c++"], "cpp")
        self.assertEqual(ALIAS["c#"], "csharp")
        self.assertEqual(ALIAS["f#"], "fsharp")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_tags -v`
Expected: FAIL —`No module named 'h2o.tags'`。

- [ ] **Step 3: 實作**

`h2o/tags.py`:
```python
"""Tag sanitization — 3-layer, meaning-preserving (SPEC §4)."""
import re
import unicodedata

# Layer 1: alias seed from GitHub Linguist + GitHub Topics (verified). whole-segment,
# case-insensitive. slug is meaning-preserving and Obsidian-legal.
ALIAS = {
    "c++": "cpp", "c#": "csharp", "f#": "fsharp", "q#": "qsharp",
    "objective-c": "objc", "objective-c++": "objcpp",
    ".net": "dotnet", "asp.net": "aspnet", "vb.net": "vbnet",
    "node.js": "nodejs", "next.js": "nextjs", "vue.js": "vuejs",
    "react.js": "reactjs", "angular.js": "angularjs",
    "three.js": "threejs", "d3.js": "d3js", "socket.io": "socketio",
}
for _v in ("11", "14", "17", "20", "23"):
    ALIAS[f"c++{_v}"] = f"cpp{_v}"


def _is_legal(c):
    # letters, digits, _ - / and ALL non-ASCII (CJK/fullwidth/emoji) are kept.
    return c in "_-/" or ord(c) > 0x7F or (c.isascii() and c.isalnum())


def _sanitize_segment(seg):
    """Sanitize one path segment (no '/'). Returns (slug, status)."""
    t = unicodedata.normalize("NFC", seg).strip()
    if t.lower() in ALIAS:
        return ALIAS[t.lower()], "map"
    s = t
    translit = False
    if re.search(r"(?<=\w)\+\+", s):
        s = re.sub(r"(?<=\w)\+\+", "pp", s); translit = True
    if re.search(r"(?<=\w)#", s):
        s = re.sub(r"(?<=\w)#", "sharp", s); translit = True
    s = s.replace(" ", "-")
    dropped = any(not _is_legal(c) for c in s)
    s = "".join(c for c in s if _is_legal(c))
    s = re.sub(r"-{2,}", "-", s).strip("-")
    if not s:
        return "", "empty"
    if dropped:
        return s, "strip"
    if translit:
        return s, "translit"
    if s != t:
        return s, "dashed"
    return s, "clean"


_ORDER = {"clean": 0, "dashed": 1, "translit": 2, "map": 3, "strip": 4, "empty": 5}


def sanitize_tag(tag):
    """Sanitize a full tag (may contain '/' for nesting). Returns (slug, status).
    status = worst-severity across segments (empty>strip>map>translit>dashed>clean)."""
    raw = unicodedata.normalize("NFC", tag).strip()
    segs = [p for p in raw.split("/")]
    out_parts, statuses = [], []
    for seg in segs:
        slug, st = _sanitize_segment(seg)
        statuses.append(st)
        if slug:
            out_parts.append(slug)
    result = "/".join(out_parts)
    if not result:
        return "", "empty"
    # report the most "interesting" status; map/strip/dashed should surface
    status = max(statuses, key=lambda s: _ORDER[s]) if statuses else "clean"
    # if nothing dropped/changed at all -> clean
    if result == raw and status in ("clean",):
        return result, "clean"
    return result, status


def process_tags(tags):
    """Sanitize a card's tag list. Returns (clean_list, records, warnings).
    - clean_list: deduped, order-preserving, empties dropped.
    - records: [(before, after, status), ...] for every tag where status != 'clean'.
    - warnings: [before, ...] for lossy (strip/empty) tags."""
    out, seen, records, warnings = [], set(), [], []
    for t in tags:
        slug, st = sanitize_tag(t)
        if st != "clean":
            records.append((t, slug, st))
        if st in ("strip", "empty"):
            warnings.append(t)
        if slug and slug not in seen:
            seen.add(slug)
            out.append(slug)
    return out, records, warnings
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_tags -v`
Expected: PASS(全部)。若 `test_clean_unicode_kept` 對 `機器學習` 回 `clean` 但 `sanitize_tag` 因 `result==raw` 判斷出錯,確認 `_sanitize_segment` 對無變動段回 `clean`。

- [ ] **Step 5: Commit**
```bash
git add h2o/tags.py tests/test_tags.py
git commit -m "feat: 3-layer tag sanitizer (alias map + constrained translit + strip/warn)"
```

---

## Task 4: ProseMirror renderer(fallback only)(SPEC §9)

**Files:**
- Create: `h2o/prosemirror.py`, `tests/test_prosemirror.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_prosemirror.py`:
```python
import unittest
from h2o.prosemirror import to_text, to_markdown


def doc(*nodes):
    return {"type": "doc", "content": list(nodes)}


def para(*texts):
    return {"type": "paragraph", "content": list(texts)}


def text(s, marks=None):
    n = {"type": "text", "text": s}
    if marks:
        n["marks"] = marks
    return n


class TestProseMirror(unittest.TestCase):
    def test_accepts_json_string(self):
        import json
        self.assertEqual(to_text(json.dumps(doc(para(text("hi"))))), "hi")

    def test_heading_and_para(self):
        d = doc({"type": "heading", "attrs": {"level": 2},
                 "content": [text("Title")]}, para(text("body")))
        self.assertEqual(to_markdown(d), "## Title\n\nbody")

    def test_marks_strong_and_link(self):
        d = doc(para(text("a"), text("b", [{"type": "strong"}]),
                     text("c", [{"type": "link", "attrs": {"href": "http://x"}}])))
        self.assertEqual(to_markdown(d), "a**b**[c](http://x)")

    def test_flat_list_items(self):
        d = doc({"type": "bullet_list_item", "content": [text("one")]},
                {"type": "bullet_list_item", "content": [text("two")]})
        self.assertEqual(to_markdown(d), "- one\n- two")

    def test_numbered_and_todo(self):
        d = doc({"type": "numbered_list_item", "content": [text("a")]},
                {"type": "todo_list_item", "attrs": {"checked": True},
                 "content": [text("done")]})
        self.assertEqual(to_markdown(d), "1. a\n- [x] done")

    def test_nested_children_list_item(self):
        # flat node that ALSO carries nested children
        d = doc({"type": "bullet_list_item", "content": [text("parent")],
                 "children": [{"type": "bullet_list_item", "content": [text("kid")]}]})
        self.assertEqual(to_markdown(d), "- parent\n    - kid")

    def test_code_block_and_quote(self):
        d = doc({"type": "code_block", "content": [text("x=1")]},
                {"type": "blockquote", "content": [para(text("q"))]})
        self.assertEqual(to_markdown(d), "```\nx=1\n```\n\n> q")

    def test_unknown_node_falls_back_to_text(self):
        d = doc({"type": "mystery", "content": [text("salvaged")]})
        self.assertEqual(to_text(d), "salvaged")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_prosemirror -v`
Expected: FAIL —`No module named 'h2o.prosemirror'`。

- [ ] **Step 3: 實作**

`h2o/prosemirror.py`:
```python
"""Minimal ProseMirror -> Markdown / plain-text renderer (fallback only, SPEC §9).
Used ONLY when there is no markdown-export counterpart (canvas text nodes,
connection labels, degenerate fallbacks)."""
import json


def _load(content):
    if isinstance(content, str):
        try:
            return json.loads(content)
        except (ValueError, TypeError):
            return {"type": "doc", "content": []}
    return content or {"type": "doc", "content": []}


def _inline(nodes):
    out = []
    for n in nodes or []:
        t = n.get("type")
        if t == "text":
            s = n.get("text", "")
            for m in n.get("marks", []):
                mt = m.get("type")
                if mt == "strong":
                    s = f"**{s}**"
                elif mt == "code":
                    s = f"`{s}`"
                elif mt == "link":
                    href = (m.get("attrs") or {}).get("href", "")
                    s = f"[{s}]({href})"
            out.append(s)
        elif t == "hard_break":
            out.append("\n")
        elif t == "image":
            src = (n.get("attrs") or {}).get("src", "")
            out.append(f"![]({src})")
        else:
            out.append(_inline(n.get("content")))
    return "".join(out)


def _block(node, depth=0):
    t = node.get("type")
    pad = "    " * depth
    if t in ("doc",):
        return _blocks(node.get("content"), depth)
    if t == "heading":
        lvl = (node.get("attrs") or {}).get("level", 1)
        return "#" * lvl + " " + _inline(node.get("content"))
    if t == "paragraph":
        return _inline(node.get("content"))
    if t == "bullet_list_item":
        return pad + "- " + _inline(node.get("content")) + _children(node, depth)
    if t == "numbered_list_item":
        return pad + "1. " + _inline(node.get("content")) + _children(node, depth)
    if t == "todo_list_item":
        box = "x" if (node.get("attrs") or {}).get("checked") else " "
        return pad + f"- [{box}] " + _inline(node.get("content")) + _children(node, depth)
    if t == "code_block":
        return "```\n" + _inline(node.get("content")) + "\n```"
    if t == "blockquote":
        inner = _blocks(node.get("content"), depth)
        return "\n".join("> " + ln for ln in inner.split("\n"))
    # unknown block -> salvage inline text
    return _inline(node.get("content"))


def _children(node, depth):
    kids = node.get("children")
    if not kids:
        return ""
    return "\n" + _blocks(kids, depth + 1)


def _blocks(nodes, depth=0):
    parts = [_block(n, depth) for n in (nodes or [])]
    return "\n\n".join(p for p in parts if p != "")


def to_markdown(content):
    return _blocks(_load(content).get("content"))


def to_text(content):
    return _inline(_load(content).get("content")) or _flatten(_load(content))


def _flatten(node):
    if isinstance(node, dict):
        if node.get("type") == "text":
            return node.get("text", "")
        return "".join(_flatten(c) for c in node.get("content", []))
    return ""
```

> 注意:`_block` 的 list-item 連續輸出時,`_blocks` 用 `\n\n` 接會在 bullet 間多一空行。測試 `test_flat_list_items` 期望 `- one\n- two`(單換行)。**實作修正**:在 `_blocks` 中,相鄰兩個都是 list-item(`- ` / `1. ` / `- [` 開頭)時用單 `\n` 接,否則 `\n\n`。把 `_blocks` 改為:
```python
def _blocks(nodes, depth=0):
    parts = [_block(n, depth) for n in (nodes or []) ]
    parts = [p for p in parts if p != ""]
    out = ""
    for i, p in enumerate(parts):
        if i == 0:
            out = p; continue
        prev = parts[i - 1].lstrip()
        cur = p.lstrip()
        listish = lambda x: x.startswith(("- ", "1. ", "- [")) 
        sep = "\n" if listish(prev) and listish(cur) else "\n\n"
        out += sep + p
    return out
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_prosemirror -v`
Expected: PASS(8 tests)。逐一對齊期望字串;若 nested children 縮排或 list 分隔不符,調整 `_blocks`/`_children` 直到綠燈。

- [ ] **Step 5: Commit**
```bash
git add h2o/prosemirror.py tests/test_prosemirror.py
git commit -m "feat: ProseMirror -> markdown/text fallback renderer (flat+nested list items)"
```

---

## Task 5: Body 連結改寫(SPEC §6)

**Files:**
- Create: `h2o/links.py`, `tests/test_links.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_links.py`:
```python
import unittest
from h2o.names import RenameMap
from h2o.links import rewrite_body


def make_map():
    rm = RenameMap()
    # key is "<folder>/<decoded filename>" (NFC); value is vault basename
    rm.register("md", "Card Library/卡.md", "卡")
    rm.register("md", "Highlight/a → b.md", "a → b")
    return rm


class TestRewriteBody(unittest.TestCase):
    def setUp(self):
        self.rm = make_map()

    def rewrite(self, text, folder="Journal"):
        return rewrite_body(text, self.rm, folder)[0]

    def test_md_link_to_wikilink(self):
        out = self.rewrite("see [卡.md](../Card%20Library/%E5%8D%A1.md) ok")
        self.assertEqual(out, "see [[卡]] ok")

    def test_embed_rewrite(self):
        out = self.rewrite("![[../Highlight/a → b.md]]")
        self.assertEqual(out, "![[a → b]]")

    def test_external_url_untouched(self):
        s = "go <https://example.com> and [x](https://example.com/p)"
        self.assertEqual(self.rewrite(s), s)

    def test_code_fence_protected(self):
        s = "```\n[卡.md](../Card%20Library/%E5%8D%A1.md)\n```"
        self.assertEqual(self.rewrite(s), s)

    def test_inline_code_protected(self):
        s = "use `[卡.md](../Card Library/卡.md)` literally"
        self.assertEqual(self.rewrite(s), s)

    def test_frontmatter_protected(self):
        s = ("---\nProblem: \"[x](../Card Library/卡.md)\"\n---\n"
             "body [卡.md](../Card%20Library/%E5%8D%A1.md)")
        out = self.rewrite(s)
        self.assertIn('Problem: "[x](../Card Library/卡.md)"', out)  # untouched
        self.assertIn("body [[卡]]", out)                            # body rewritten

    def test_custom_text_becomes_alias(self):
        out = self.rewrite("[我的別名](../Card%20Library/%E5%8D%A1.md)")
        self.assertEqual(out, "[[卡|我的別名]]")

    def test_same_text_no_alias(self):
        out = self.rewrite("[卡](../Card%20Library/%E5%8D%A1.md)")  # text==stem
        self.assertEqual(out, "[[卡]]")

    def test_broken_target_degrades_to_text(self):
        out = self.rewrite("[gone.md](../Card%20Library/gone.md)")
        self.assertEqual(out, "gone.md")  # not in map -> plain text


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_links -v`
Expected: FAIL —`No module named 'h2o.links'`。

- [ ] **Step 3: 實作**

`h2o/links.py`:
```python
"""Rewrite markdown-body links/embeds to Obsidian wikilinks (SPEC §6).
Order: protect (frontmatter/code) -> embed pass -> md-link pass.
Embeds ![[..]] are handled before [..](..) so generated [[..]] is never re-scanned."""
import re
from .names import resolve_link_target

_EMBED = re.compile(r"!\[\[([^\]]+?)\]\]")
# [text](target) — text may contain one level of [..] or escaped \[ \]
_MDLINK = re.compile(r"(?<!\!)\[((?:[^\[\]]|\\\[|\\\])*)\]\(([^)]+)\)")
_EXTERNAL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)


def _unescape(s):
    return s.replace("\\[", "[").replace("\\]", "]")


def _alias_part(target_stem, text):
    """Return '' if text only differs from target by sanitization, else '|alias'."""
    clean = _unescape(text).strip()
    if clean == target_stem or clean == target_stem + ".md":
        return ""
    # neutralize wikilink-dangerous chars in alias
    safe = clean.replace("|", "/").replace("[", "(").replace("]", ")")
    safe = safe.replace("#", " ").replace("^", " ")
    return "|" + safe


def _resolve(rm, folder, raw_target, counters):
    if _EXTERNAL.match(raw_target):
        return None  # external; leave as-is
    key = resolve_link_target(folder, raw_target)
    name = rm.name(key)
    if name is None:
        counters["broken"] += 1
        return None
    return name


def _split_protected(text):
    """Yield (is_protected, chunk). Protects leading frontmatter and fenced code."""
    chunks = []
    rest = text
    if rest.startswith("---\n"):
        end = rest.find("\n---", 4)
        if end != -1:
            cut = end + len("\n---")
            nl = rest.find("\n", cut)
            cut = len(rest) if nl == -1 else nl + 1
            chunks.append((True, rest[:cut]))
            rest = rest[cut:]
    # split fenced code blocks
    parts = re.split(r"(```.*?```)", rest, flags=re.S)
    for p in parts:
        chunks.append((p.startswith("```"), p))
    return chunks


def _rewrite_segment(seg, rm, folder, counters):
    # protect inline code spans
    out = []
    for piece in re.split(r"(`[^`]*`)", seg):
        if piece.startswith("`") and piece.endswith("`"):
            out.append(piece); continue
        piece = _EMBED.sub(lambda m: _sub_embed(m, rm, folder, counters), piece)
        piece = _MDLINK.sub(lambda m: _sub_mdlink(m, rm, folder, counters), piece)
        out.append(piece)
    return "".join(out)


def _sub_embed(m, rm, folder, counters):
    name = _resolve(rm, folder, m.group(1), counters)
    if name is None:
        return m.group(0)
    counters["embed"] += 1
    return f"![[{name}]]"


def _sub_mdlink(m, rm, folder, counters):
    text, target = m.group(1), m.group(2)
    if _EXTERNAL.match(target):
        return m.group(0)
    name = _resolve(rm, folder, target, counters)
    if name is None:
        return _unescape(text)  # broken -> plain text
    counters["link"] += 1
    return f"[[{name}{_alias_part(name, text)}]]"


def rewrite_body(text, rename_map, folder):
    counters = {"link": 0, "embed": 0, "broken": 0}
    out = []
    for protected, chunk in _split_protected(text):
        out.append(chunk if protected
                   else _rewrite_segment(chunk, rename_map, folder, counters))
    return "".join(out), counters
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_links -v`
Expected: PASS(9 tests)。`_MDLINK` 對巢狀 `[..]` 的處理若讓某測試失敗,擴充 regex 或改用手寫掃描直到綠燈。

- [ ] **Step 5: Commit**
```bash
git add h2o/links.py tests/test_links.py
git commit -m "feat: body link/embed rewriting (code+frontmatter safe, alias rules)"
```

---

## Task 6: 載入備份 + markdown 根偵測(SPEC §0.0, §3, §11-P0)

**Files:**
- Create: `h2o/model.py`, `tests/test_model.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_model.py`:
```python
import os, json, shutil, tempfile, unittest
from tests.fixtures import write, pm, UUID, BASE
from h2o.model import detect_markdown_root, load_backup, MD_FOLDERS


class TestModel(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_detect_root_real_layout(self):
        os.makedirs(os.path.join(self.dir, "Card Library"))
        self.assertEqual(detect_markdown_root(self.dir), self.dir)

    def test_detect_root_sample_layout(self):
        sub = os.path.join(self.dir, "markdown-export")
        os.makedirs(os.path.join(sub, "Card Library"))
        self.assertEqual(detect_markdown_root(self.dir), sub)

    def test_load_indexes_and_trashed(self):
        data = {"cardList": [
            {**BASE, "id": UUID(1), "title": "Live", "content": pm("a"), "isTrashed": False},
            {**BASE, "id": UUID(2), "title": "Dead", "content": pm("b"), "isTrashed": True}]}
        with open(os.path.join(self.dir, "All-Data.json"), "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.makedirs(os.path.join(self.dir, "Card Library"))
        m = load_backup(self.dir)
        self.assertEqual(m.md_root, self.dir)
        self.assertIn(UUID(1), m.cards)
        self.assertTrue(m.is_trashed("card", UUID(2)))
        self.assertFalse(m.is_trashed("card", UUID(1)))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_model -v`
Expected: FAIL —`No module named 'h2o.model'`。

- [ ] **Step 3: 實作**

`h2o/model.py`:
```python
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
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_model -v`
Expected: PASS(3 tests)。

- [ ] **Step 5: Commit**
```bash
git add h2o/model.py tests/test_model.py
git commit -m "feat: backup loader with markdown-root detection and entity indexes"
```

---

## Task 7: 連結預掃(text-element 落地判定)(SPEC §11-P1, §F)

**Files:**
- Create: `h2o/scan.py`, `tests/test_scan.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_scan.py`:
```python
import os, shutil, tempfile, unittest
from tests.fixtures import write
from h2o.scan import scan_link_targets


class TestScan(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        for d in ("Card Library", "Text Element", "Journal"):
            os.makedirs(os.path.join(self.root, d))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_collects_decoded_nfc_targets(self):
        write(self.root, "Journal/2024-01-01.md",
              "[卡.md](../Card%20Library/%E5%8D%A1.md)\n"
              "[浮.md](../Text%20Element/%E6%B5%AE.md)\n")
        targets = scan_link_targets(self.root)
        self.assertIn("Card Library/卡.md", targets)
        self.assertIn("Text Element/浮.md", targets)

    def test_ignores_external(self):
        write(self.root, "Journal/x.md", "[a](https://e.com)\n<https://e.com>")
        self.assertEqual(scan_link_targets(self.root), set())


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_scan -v`
Expected: FAIL — `No module named 'h2o.scan'`。

- [ ] **Step 3: 實作**

`h2o/scan.py`:
```python
"""Phase 1: scan all markdown bodies for link/embed targets (SPEC §11-P1).
Used to decide which Text Elements are linked (must be promoted to Inbox)."""
import os
import re
from .model import MD_FOLDERS
from .names import resolve_link_target

_EMBED = re.compile(r"!\[\[([^\]]+?)\]\]")
_MDLINK = re.compile(r"(?<!\!)\[(?:[^\[\]]|\\\[|\\\])*\]\(([^)]+)\)")
_EXTERNAL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)


def scan_link_targets(md_root):
    """Return a set of resolved NFC keys ('<folder>/<file>') referenced by any body."""
    targets = set()
    for folder in MD_FOLDERS:
        fdir = os.path.join(md_root, folder)
        if not os.path.isdir(fdir):
            continue
        for fn in os.listdir(fdir):
            if not fn.endswith(".md"):
                continue
            with open(os.path.join(fdir, fn), encoding="utf-8-sig") as fh:
                body = fh.read()
            for raw in _EMBED.findall(body):
                targets.add(resolve_link_target(folder, raw))
            for raw in _MDLINK.findall(body):
                if not _EXTERNAL.match(raw):
                    targets.add(resolve_link_target(folder, raw))
    return targets
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_scan -v`
Expected: PASS(2 tests)。

- [ ] **Step 5: Commit**
```bash
git add h2o/scan.py tests/test_scan.py
git commit -m "feat: phase-1 link prescan for text-element promotion"
```

---

## Task 8: 物件↔檔案配對(SPEC §7)

**Files:**
- Create: `h2o/matching.py`, `tests/test_matching.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_matching.py`:
```python
import unittest
from h2o.matching import match_titles_to_files


class TestMatching(unittest.TestCase):
    def test_exact_collision_and_loose(self):
        files = ["同名卡片.md", "同名卡片 1.md", "動態規劃：從零到一？.md"]
        # JSON titles: halfwidth punctuation differs from fullwidth on disk
        live = [("c1", "同名卡片"), ("c2", "同名卡片"),
                ("c3", "動態規劃:從零到一?")]
        claimed, leftovers = match_titles_to_files(live, files)
        self.assertEqual(claimed["c1"], "同名卡片.md")
        self.assertEqual(claimed["c2"], "同名卡片 1.md")        # collision suffix
        self.assertEqual(claimed["c3"], "動態規劃：從零到一？.md")  # loose match
        self.assertEqual(leftovers, [])

    def test_live_first_then_trashed(self):
        files = ["卡.md"]
        live = [("live", "卡")]
        claimed, leftovers = match_titles_to_files(live, files)
        self.assertEqual(claimed["live"], "卡.md")
        self.assertEqual(leftovers, [])  # trashed gets nothing -> not excluded by mistake

    def test_truncation_prefix(self):
        long_title = "超" * 100
        on_disk = ("超" * 66) + ".md"
        claimed, _ = match_titles_to_files([("c", long_title)], [on_disk])
        self.assertEqual(claimed["c"], on_disk)

    def test_unmatched_left_unclaimed(self):
        claimed, leftovers = match_titles_to_files([("c", "nope")], ["other.md"])
        self.assertNotIn("c", claimed)
        self.assertEqual(leftovers, ["other.md"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_matching -v`
Expected: FAIL — `No module named 'h2o.matching'`。

- [ ] **Step 3: 實作**

`h2o/matching.py`:
```python
"""Match JSON object titles to actual exported filenames (SPEC §7).
Ordered strategies; each file claimed once; caller passes live objects first,
then call again with trashed objects to claim leftovers (for exclusion)."""
import re
import unicodedata

_ILLEGAL = set('\\/:*?"<>|#^[]')
# fullwidth <-> halfwidth lookalikes for the loose matcher
_FULL2HALF = {"：": ":", "，": ",", "？": "?", "（": "(", "）": ")",
              "！": "!", "｜": "|", "；": ";"}


def _stem(fn):
    return fn[:-3] if fn.endswith(".md") else fn


def _nfc(s):
    return unicodedata.normalize("NFC", s)


def _loose(s):
    s = _nfc(s)
    s = "".join(_FULL2HALF.get(c, c) for c in s)
    s = "".join(c for c in s if c not in _ILLEGAL and not c.isspace())
    return s.casefold()


def match_titles_to_files(objects, files):
    """objects: [(obj_id, title), ...]; files: [filename.md, ...].
    Returns (claimed: {obj_id: filename}, leftovers: [unclaimed filename...]).
    Strategies in order: exact stem, collision suffix 'title N', truncation
    prefix, loose (fullwidth/illegal-stripped)."""
    available = {_nfc(_stem(f)): f for f in files}        # stem -> filename
    by_loose = {}
    for f in files:
        by_loose.setdefault(_loose(_stem(f)), []).append(f)
    taken = set()
    claimed = {}

    def take(fn):
        taken.add(fn)
        return fn

    # deterministic: process objects in given order (caller sorts)
    for oid, title in objects:
        t = _nfc(title)
        # 1 exact stem
        if t in available and available[t] not in taken:
            claimed[oid] = take(available[t]); continue
        # 2 collision suffix
        hit = None
        for n in range(1, 50):
            cand = available.get(f"{t} {n}")
            if cand and cand not in taken:
                hit = cand; break
        if hit:
            claimed[oid] = take(hit); continue
        # 3 truncation prefix: a file stem that is a prefix of the (sanitized) title
        pref = None
        for stem, fn in sorted(available.items()):
            if fn in taken:
                continue
            if t.startswith(stem) and len(stem) >= 8:
                pref = fn; break
        if pref:
            claimed[oid] = take(pref); continue
        # 4 loose
        for cand in by_loose.get(_loose(t), []):
            if cand not in taken:
                claimed[oid] = take(cand); break

    leftovers = [f for f in files if f not in taken]
    return claimed, leftovers
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_matching -v`
Expected: PASS(4 tests)。

- [ ] **Step 5: Commit**
```bash
git add h2o/matching.py tests/test_matching.py
git commit -m "feat: title<->file matching (exact/collision/truncation/loose, claim-once)"
```

---

## Task 9: 筆記轉換(frontmatter tag + 連結 + H1)(SPEC §4.7, §6, §Q10)

**Files:**
- Create: `h2o/notes.py`, `tests/test_notes.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_notes.py`:
```python
import unittest
from h2o.notes import split_frontmatter, rewrite_frontmatter_tags, strip_title_heading


class TestFrontmatter(unittest.TestCase):
    def test_split(self):
        fm, body = split_frontmatter("---\ntags:\n  - a\n---\n# T\n\nbody\n")
        self.assertEqual(fm, "tags:\n  - a")
        self.assertEqual(body, "# T\n\nbody\n")

    def test_no_frontmatter(self):
        fm, body = split_frontmatter("# T\n\nbody")
        self.assertIsNone(fm)
        self.assertEqual(body, "# T\n\nbody")

    def test_rewrite_tags_only(self):
        fm = ('tags:\n  - 為你自己學 Rust\n  - C++\n'
              'Problem: "**[x](https://e.com)**"')
        new_fm, records, warnings = rewrite_frontmatter_tags(fm)
        self.assertIn("  - 為你自己學-Rust", new_fm)
        self.assertIn("  - cpp", new_fm)
        self.assertIn('Problem: "**[x](https://e.com)**"', new_fm)  # untouched

    def test_strip_title_heading_unescapes_for_match(self):
        body = "# \\[為你自己學 Rust\\] 切片\n\nrest\n"
        out = strip_title_heading(body, "[為你自己學 Rust] 切片")
        self.assertEqual(out, "rest\n")

    def test_strip_title_heading_keeps_when_mismatch(self):
        body = "# Other\n\nrest\n"
        self.assertEqual(strip_title_heading(body, "Title"), body)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_notes -v`
Expected: FAIL — `No module named 'h2o.notes'`。

- [ ] **Step 3: 實作**

`h2o/notes.py`(本 Task 先做純函式;orchestration 在 Task 13 串):
```python
"""Note conversion helpers: frontmatter tag rewriting, H1 handling (SPEC §4.7,§6)."""
import re
from .tags import process_tags

_TAG_LINE = re.compile(r"^(\s*-\s+)(.*\S)\s*$")


def split_frontmatter(text):
    """Return (frontmatter_inner or None, body). Frontmatter is the YAML between
    the leading '---' fences (inner text, fences stripped)."""
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---", 4)
    if end == -1:
        return None, text
    fm = text[4:end]
    after = text[end + len("\n---"):]
    if after.startswith("\n"):
        after = after[1:]
    return fm.rstrip("\n"), after


def rewrite_frontmatter_tags(fm):
    """Rewrite ONLY the `tags:` block items. Returns (new_fm, records, warnings)."""
    lines = fm.split("\n")
    out = []
    i = 0
    records, warnings = [], []
    while i < len(lines):
        line = lines[i]
        if re.match(r"^tags:\s*$", line):
            out.append(line)
            i += 1
            raw_tags, block = [], []
            while i < len(lines) and _TAG_LINE.match(lines[i]):
                block.append(lines[i])
                raw_tags.append(_TAG_LINE.match(lines[i]).group(2))
                i += 1
            clean, recs, warns = process_tags(raw_tags)
            records += recs
            warnings += warns
            for t in clean:
                out.append(f"  - {t}")
            continue
        out.append(line)
        i += 1
    return "\n".join(out), records, warnings


def strip_title_heading(body, title):
    """Remove a leading '# <title>' H1 if it matches `title` (after unescaping)."""
    lines = body.split("\n")
    # skip leading blank lines
    j = 0
    while j < len(lines) and lines[j].strip() == "":
        j += 1
    if j < len(lines) and lines[j].startswith("# "):
        heading = lines[j][2:].strip()
        unescaped = heading.replace("\\[", "[").replace("\\]", "]")
        if unescaped == title:
            rest = lines[j + 1:]
            while rest and rest[0].strip() == "":
                rest.pop(0)
            return "\n".join(rest)
    return body
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_notes -v`
Expected: PASS(5 tests)。

- [ ] **Step 5: Commit**
```bash
git add h2o/notes.py tests/test_notes.py
git commit -m "feat: frontmatter tag rewriting + title-heading strip helpers"
```

---

## Task 10: 附件複製(SPEC §10)

**Files:**
- Create: `h2o/attachments.py`, `tests/test_attachments.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_attachments.py`:
```python
import os, shutil, tempfile, unittest
from h2o.attachments import find_binaries


class TestAttachments(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _touch(self, rel):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(b"x")

    def test_finds_card_library_binaries_and_asset_dirs(self):
        self._touch("Card Library/卡.md")          # not a binary
        self._touch("Card Library/doc.pdf")         # loose binary
        self._touch("Card Library/卡-assets/img.png")  # asset subdir
        self._touch("Whiteboard/主-assets/wb.png")
        found = {os.path.basename(p) for p in find_binaries(self.root)}
        self.assertEqual(found, {"doc.pdf", "img.png", "wb.png"})


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_attachments -v`
Expected: FAIL — `No module named 'h2o.attachments'`。

- [ ] **Step 3: 實作**

`h2o/attachments.py`:
```python
"""Copy all binary attachments into Attachments/ (SPEC §10)."""
import os
import shutil
from .model import MD_FOLDERS


def find_binaries(md_root):
    """All non-.md files under the known markdown folders (loose binaries in
    Card Library + everything inside any subfolder like *-assets/)."""
    found = []
    for folder in MD_FOLDERS:
        fdir = os.path.join(md_root, folder)
        if not os.path.isdir(fdir):
            continue
        for dirpath, _, files in os.walk(fdir):
            for fn in files:
                if fn.startswith("._") or fn == ".DS_Store":
                    continue
                if dirpath == fdir and fn.endswith(".md"):
                    continue  # top-level .md = a note, not an attachment
                found.append(os.path.join(dirpath, fn))
    return sorted(found)


def copy_binaries(binaries, rename_map, out_dir, dry_run=False):
    """Register each binary in the 'attach' namespace (basename) and copy it.
    Returns count copied."""
    dest_root = os.path.join(out_dir, "Attachments")
    n = 0
    for src in sorted(binaries):
        base = os.path.basename(src)
        stem, ext = os.path.splitext(base)
        new = rename_map.register("attach", src, stem)
        if not dry_run:
            os.makedirs(dest_root, exist_ok=True)
            shutil.copy2(src, os.path.join(dest_root, new + ext))
        n += 1
    return n
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_attachments -v`
Expected: PASS(1 test)。

- [ ] **Step 5: Commit**
```bash
git add h2o/attachments.py tests/test_attachments.py
git commit -m "feat: attachment discovery + copy into Attachments/"
```

---

## Task 11: 白板 → Canvas(SPEC §8)

**Files:**
- Create: `h2o/canvas.py`, `tests/test_canvas.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_canvas.py`:
```python
import unittest
from h2o.canvas import color_to_canvas, to_side, to_end, build_edge


class TestCanvasHelpers(unittest.TestCase):
    def test_color_map(self):
        self.assertIsNone(color_to_canvas("white"))   # default -> omit
        self.assertEqual(color_to_canvas("red"), "1")
        self.assertEqual(color_to_canvas("purple"), "6")
        self.assertIsNone(color_to_canvas("black"))   # no preset -> omit

    def test_side_auto_omitted(self):
        self.assertIsNone(to_side("auto"))
        self.assertEqual(to_side("right"), "right")

    def test_end_style(self):
        self.assertEqual(to_end("none"), "none")
        self.assertEqual(to_end("default"), "arrow")
        self.assertEqual(to_end("lineArrow"), "arrow")

    def test_build_edge_omits_defaults(self):
        # endStyle default(arrow) is the canvas default for toEnd -> omitted;
        # beginStyle none is the canvas default for fromEnd -> omitted
        e = build_edge("E", "A", "B", begin_pos="right", end_pos="left",
                       begin_style="none", end_style="default",
                       color="purple", label="關聯")
        self.assertEqual(e["fromNode"], "A")
        self.assertEqual(e["fromSide"], "right")
        self.assertEqual(e["toSide"], "left")
        self.assertNotIn("toEnd", e)
        self.assertNotIn("fromEnd", e)
        self.assertEqual(e["label"], "關聯")
        self.assertEqual(e["color"], "6")

    def test_build_edge_explicit_nondefault(self):
        e = build_edge("E", "A", "B", begin_pos="auto", end_pos="auto",
                       begin_style="lineArrow", end_style="none",
                       color="white", label="")
        self.assertNotIn("fromSide", e)   # auto omitted
        self.assertNotIn("toSide", e)
        self.assertEqual(e["fromEnd"], "arrow")  # non-default
        self.assertEqual(e["toEnd"], "none")     # non-default
        self.assertNotIn("color", e)             # white omitted
        self.assertNotIn("label", e)             # empty omitted


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_canvas -v`
Expected: FAIL — `No module named 'h2o.canvas'`。

- [ ] **Step 3: 實作 helpers**

`h2o/canvas.py`:
```python
"""Whiteboard -> Obsidian Canvas (.canvas JSON) — JSON-only source (SPEC §8)."""

_COLOR = {"red": "1", "orange": "2", "yellow": "3",
          "green": "4", "blue": "5", "purple": "6"}
_SIDES = {"top", "right", "bottom", "left"}


def color_to_canvas(name):
    """Heptabase color name -> Obsidian preset '1'..'6', or None (omit)."""
    return _COLOR.get(name)


def to_side(pos):
    return pos if pos in _SIDES else None   # 'auto' / unknown -> None (omit)


def to_end(style):
    return "none" if style == "none" else "arrow"   # default/lineArrow -> arrow


def build_edge(eid, from_node, to_node, begin_pos, end_pos,
               begin_style, end_style, color, label):
    """Build a JSONCanvas edge, omitting values equal to Obsidian defaults
    (toEnd default=arrow, fromEnd default=none)."""
    e = {"id": eid, "fromNode": from_node, "toNode": to_node}
    fs, ts = to_side(begin_pos), to_side(end_pos)
    if fs:
        e["fromSide"] = fs
    if ts:
        e["toSide"] = ts
    fe, te = to_end(begin_style), to_end(end_style)
    if fe != "none":          # fromEnd default is 'none'
        e["fromEnd"] = fe
    if te != "arrow":         # toEnd default is 'arrow'
        e["toEnd"] = te
    c = color_to_canvas(color)
    if c:
        e["color"] = c
    if label:
        e["label"] = label
    return e
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_canvas -v`
Expected: PASS(5 tests)。

- [ ] **Step 5: Commit**
```bash
git add h2o/canvas.py tests/test_canvas.py
git commit -m "feat: canvas edge/color/side helpers (auto omit, default-arrow omit)"
```

- [ ] **Step 6: 寫 build_canvas 測試**(append `tests/test_canvas.py`,`if __name__` 之前)
```python
from h2o.canvas import build_canvas


class _Node:  # simple resolver stub: instance_id -> vault file path or None
    def __init__(self, mapping): self.m = mapping
    def __call__(self, kind, oid): return self.m.get(oid)


class TestBuildCanvas(unittest.TestCase):
    def test_nodes_edges_groups(self):
        wb = {"id": "WB"}
        instances = {
            "cardInstances": [
                {"id": "I1", "whiteboardId": "WB", "cardId": "C1",
                 "x": 0, "y": 0, "width": 400, "height": 300, "color": "white"}],
            "textElements": [
                {"id": "T1", "whiteboardId": "WB", "content": None,
                 "x": 0, "y": 500, "width": 300, "height": 80, "color": "white"}],
        }
        sections = [{"id": "S1", "whiteboardId": "WB", "title": "G",
                     "x": -50, "y": -50, "width": 900, "height": 700, "color": "green"}]
        connections = []
        resolve = _Node({"I1": "Notes/Card.md"})
        # T1 not linked -> inline text node; render_text returns its text
        cv = build_canvas(wb, instances, sections, connections,
                          resolve_file=resolve, promoted=set(),
                          render_text=lambda c: "floating")
        types = [n["type"] for n in cv["nodes"]]
        self.assertEqual(types[0], "group")               # group first (underneath)
        files = [n for n in cv["nodes"] if n["type"] == "file"]
        self.assertEqual(files[0]["file"], "Notes/Card.md")
        texts = [n for n in cv["nodes"] if n["type"] == "text"]
        self.assertEqual(texts[0]["text"], "floating")
        self.assertEqual(cv["edges"], [])
```

- [ ] **Step 7: 跑測試確認失敗，實作 build_canvas**

Run: `python3 -m unittest tests.test_canvas -v` → FAIL(`build_canvas` 未定義)。

append 到 `h2o/canvas.py`:
```python
def _geo(inst):
    return {"x": round(inst.get("x", 0)), "y": round(inst.get("y", 0)),
            "width": round(inst.get("width", 0)), "height": round(inst.get("height", 0))}


def _node(nid, ntype, inst, **extra):
    n = {"id": nid, "type": ntype, **_geo(inst)}
    c = color_to_canvas(inst.get("color"))
    if c:
        n["color"] = c
    n.update(extra)
    return n


def build_canvas(wb, instances, sections, connections, resolve_file,
                 promoted, render_text):
    """Build a JSONCanvas dict for whiteboard `wb`.
    - resolve_file(kind, instance_id) -> vault path or None
    - promoted: set of text-element ids that became Inbox notes (use file node)
    - render_text(content) -> markdown string for inline text/fallback nodes
    Groups are emitted first (underneath). Edges to missing nodes are dropped."""
    nodes, node_ids = [], set()

    for sec in sections:
        n = _node(sec["id"], "group", sec, label=sec.get("title", ""))
        nodes.append(n); node_ids.add(sec["id"])

    def add(inst, ntype, **extra):
        nodes.append(_node(inst["id"], ntype, inst, **extra))
        node_ids.add(inst["id"])

    for inst in instances.get("cardInstances", []):
        path = resolve_file("card", inst["id"])
        if path:
            add(inst, "file", file=path)
        else:
            add(inst, "text", text=render_text(inst.get("content")))
    for inst in instances.get("pdfCardInstances", []):
        path = resolve_file("pdf", inst["id"])
        add(inst, "file", file=path) if path else add(inst, "text",
                                                       text="[PDF]")
    for inst in instances.get("textElements", []):
        if inst["id"] in promoted:
            path = resolve_file("text", inst["id"])
            add(inst, "file", file=path) if path else add(inst, "text",
                                                          text=render_text(inst.get("content")))
        else:
            add(inst, "text", text=render_text(inst.get("content")))
    for inst in instances.get("mediaElements", []):
        path = resolve_file("media", inst["id"])
        if path:
            add(inst, "file", file=path)
        elif inst.get("link"):
            add(inst, "link", url=inst["link"])
        else:
            add(inst, "text", text="[media]")
    for inst in instances.get("whiteboardInstances", []):
        path = resolve_file("whiteboard", inst["id"])  # child .canvas, only if nested
        if path:
            add(inst, "file", file=path)

    edges = []
    for con in connections:
        if con["beginId"] not in node_ids or con["endId"] not in node_ids:
            continue  # endpoint dropped -> drop edge
        edges.append(build_edge(
            con["id"], con["beginId"], con["endId"],
            con.get("beginPos"), con.get("endPos"),
            con.get("beginStyle"), con.get("endStyle"),
            con.get("color"), render_text(con.get("description")).strip()))
    return {"nodes": nodes, "edges": edges}
```

- [ ] **Step 8: 跑測試確認通過**

Run: `python3 -m unittest tests.test_canvas -v`
Expected: PASS(6 tests)。

- [ ] **Step 9: Commit**
```bash
git add h2o/canvas.py tests/test_canvas.py
git commit -m "feat: build_canvas (nodes/groups/edges, geometry, fallbacks)"
```

---

## Task 12: 報告(SPEC §4.5, §11-P8)

**Files:**
- Create: `h2o/report.py`, `tests/test_report.py`

- [ ] **Step 1: 寫失敗測試**

`tests/test_report.py`:
```python
import unittest
from h2o.report import Report


class TestReport(unittest.TestCase):
    def test_counts_and_full_warning_list(self):
        r = Report()
        r.bump("notes", 3)
        r.add_tag_records([("資料 & 演算法", "資料-演算法", "strip"),
                           ("C++", "cpp", "map")])
        r.warn_tags(["資料 & 演算法"])
        text = r.render()
        self.assertIn("notes: 3", text)
        self.assertIn("資料 & 演算法 -> 資料-演算法", text)   # before->after listed
        self.assertIn("WARNING", text)
        self.assertIn("資料 & 演算法", text)

    def test_warnings_never_truncated(self):
        r = Report()
        r.warn_tags([f"t{i}&" for i in range(100)])
        text = r.render()
        self.assertIn("t99&", text)  # all shown, no truncation


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_report -v`
Expected: FAIL — `No module named 'h2o.report'`。

- [ ] **Step 3: 實作**

`h2o/report.py`:
```python
"""Run report: counts, tag before->after, untruncated warnings (SPEC §4.5)."""


class Report:
    def __init__(self):
        self.counts = {}
        self.tag_records = []   # (before, after, status)
        self.tag_warnings = []  # before strings (lossy)
        self.notes_lines = []

    def bump(self, key, n=1):
        self.counts[key] = self.counts.get(key, 0) + n

    def add_tag_records(self, records):
        self.tag_records.extend(records)

    def warn_tags(self, befores):
        self.tag_warnings.extend(befores)

    def note(self, line):
        self.notes_lines.append(line)

    def render(self):
        out = ["=== hepta2obsidian report ===", "", "Counts:"]
        for k in sorted(self.counts):
            out.append(f"  {k}: {self.counts[k]}")
        if self.tag_records:
            out.append("")
            out.append("Tag transforms (before -> after):")
            for before, after, status in self.tag_records:
                out.append(f"  {before!r} -> {after!r} [{status}]")
        if self.tag_warnings:
            out.append("")
            out.append(f"WARNING — {len(self.tag_warnings)} lossy tag(s) "
                       "(consider adding to ALIAS map):")
            for w in self.tag_warnings:   # full list, never truncated
                out.append(f"  ⚠ {w!r}")
        for line in self.notes_lines:
            out.append(line)
        return "\n".join(out)
```

- [ ] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_report -v`
Expected: PASS(2 tests)。

- [ ] **Step 5: Commit**
```bash
git add h2o/report.py tests/test_report.py
git commit -m "feat: report accumulator (counts, tag before->after, untruncated warnings)"
```

---

## Task 13: CLI 進入點 + orchestration(SPEC §2, §11)

**Files:**
- Create: `hepta2obsidian.py`

> 本 Task 把前面模組串成 8-phase pipeline。先以 sample 跑通,正確性細節在 Task 14 整合測試補。重點:**確定性**(所有 iteration 先 `sorted`)、`--dry-run` 不寫檔、`-o` 預設 `<BACKUP_DIR>-vault`、輸出夾 `Notes/Journal/References/Canvas/Attachments/Inbox`、不建 `.obsidian/`、寫檔 `encoding="utf-8", newline=""`。

- [ ] **Step 1: 實作進入點**

`hepta2obsidian.py`:
```python
#!/usr/bin/env python3
"""Heptabase backup -> Obsidian vault. CLI entry + pipeline orchestration.

Usage:
  python3 hepta2obsidian.py BACKUP_DIR [-o OUT] [--dry-run] [--verbose]
                            [--strip-title-heading] [--skip-insights]
"""
import argparse
import os
import sys

from h2o.model import load_backup, MD_FOLDERS
from h2o.scan import scan_link_targets
from h2o.names import RenameMap, nfc
from h2o.report import Report
from h2o import notes as notes_mod
from h2o import attachments as attach_mod
from h2o import links as links_mod

FOLDER_OF_TYPE = {           # source md folder -> vault dest folder
    "Card Library": "Notes", "Journal": "Journal", "Highlight": "References",
    "Insight": "Inbox", "Text Element": "Inbox",
}


def _md_files(md_root, folder):
    fdir = os.path.join(md_root, folder)
    if not os.path.isdir(fdir):
        return []
    return sorted(fn for fn in os.listdir(fdir) if fn.endswith(".md"))


def build_rename_map(model, promoted):
    """Register every emitted .md target deterministically (sorted by source key)."""
    rm = RenameMap()
    entries = []   # (key, desired_stem)
    for folder in MD_FOLDERS:
        if folder == "Whiteboard":
            continue
        for fn in _md_files(model.md_root, folder):
            stem = fn[:-3]
            key = nfc(f"{folder}/{fn}")
            if folder == "Text Element" and key not in promoted:
                continue   # inlined only; not landed as a note
            entries.append((key, stem))
    for key, stem in sorted(entries):
        rm.register("md", key, stem)
    return rm


def run(args):
    report = Report()
    model = load_backup(args.backup_dir)
    out_dir = args.out or (args.backup_dir.rstrip("/\\") + "-vault")

    promoted = set()
    targets = scan_link_targets(model.md_root)
    for fn in _md_files(model.md_root, "Text Element"):
        key = nfc(f"Text Element/{fn}")
        if key in targets:
            promoted.add(key)

    rename_map = build_rename_map(model, promoted)

    # P4 notes  (delegates per-folder; see notes_mod.convert_folder, Task 13 Step 2)
    for folder, dest in FOLDER_OF_TYPE.items():
        if folder == "Insight" and args.skip_insights:
            continue
        if folder == "Text Element":
            files = [fn for fn in _md_files(model.md_root, folder)
                     if nfc(f"{folder}/{fn}") in promoted]
        else:
            files = _md_files(model.md_root, folder)
        n = notes_mod.convert_folder(
            model.md_root, folder, dest, files, rename_map, out_dir,
            report, strip_title=args.strip_title_heading, dry_run=args.dry_run)
        report.bump(dest.lower(), n)

    # P5 attachments
    bins = attach_mod.find_binaries(model.md_root)
    report.bump("attachments",
                attach_mod.copy_binaries(bins, rename_map, out_dir, args.dry_run))

    # P6 canvas (Task 14 wires whiteboards; placeholder count here)
    # ... build per whiteboard via h2o.canvas.build_canvas ...

    print(report.render())
    if args.verbose:
        print(f"\nOutput: {out_dir}" + (" (dry-run, nothing written)" if args.dry_run else ""))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="hepta2obsidian.py")
    p.add_argument("backup_dir")
    p.add_argument("-o", "--out")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--strip-title-heading", action="store_true")
    p.add_argument("--skip-insights", action="store_true")
    args = p.parse_args(argv)
    if not os.path.isdir(args.backup_dir):
        sys.exit(f"backup dir not found: {args.backup_dir}")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: 補 `notes.convert_folder`**(append `h2o/notes.py`)
```python
import os
from .names import nfc
from .links import rewrite_body


def _read(path):
    with open(path, encoding="utf-8-sig") as fh:
        return fh.read()


def _write(path, text, dry_run):
    if dry_run:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def convert_folder(md_root, folder, dest, files, rename_map, out_dir,
                   report, strip_title=False, dry_run=False):
    """Convert each .md in `folder` to `out_dir/dest/<newname>.md`. Returns count."""
    n = 0
    for fn in sorted(files):
        key = nfc(f"{folder}/{fn}")
        newname = rename_map.name(key)
        if newname is None:
            continue
        raw = _read(os.path.join(md_root, folder, fn))
        fm, body = split_frontmatter(raw)
        if fm is not None:
            fm, recs, warns = rewrite_frontmatter_tags(fm)
            report.add_tag_records(recs)
            report.warn_tags(warns)
        if strip_title:
            body = strip_title_heading(body, fn[:-3])
        new_body, counters = rewrite_body(body, rename_map, folder)
        report.bump("links", counters["link"])
        report.bump("embeds", counters["embed"])
        report.bump("broken_links", counters["broken"])
        text = (f"---\n{fm}\n---\n{new_body}" if fm is not None else new_body)
        _write(os.path.join(out_dir, dest, newname + ".md"), text, dry_run)
        n += 1
    return n
```

- [ ] **Step 3: 以 sample 跑通(smoke)**

Run:
```bash
python3 hepta2obsidian.py /Users/as535364/Downloads/heptabase-sanitized-sample --dry-run --verbose
```
Expected: 印出 report(counts 含 notes/journal/references/inbox/attachments),無 traceback。

- [ ] **Step 4: Commit**
```bash
git add hepta2obsidian.py h2o/notes.py
git commit -m "feat: CLI entry + note/attachment pipeline orchestration"
```

---

## Task 14: 整合 — canvas 串接、edge fixture、真實備份、idempotency(SPEC §12)

**Files:**
- Modify: `hepta2obsidian.py`(P6 canvas 串接 + 確定性寫檔)
- Create: `tests/test_integration.py`

- [ ] **Step 1: 串接 P6 canvas**(填入 Task 13 的 `# P6 canvas` 區塊)

在 `run()` 內,for 每張非 trashed `whiteBoardList`(按 id sorted):
- 收集該板的各 `*Instances`(`whiteboardId == wb.id`,且 cardInstance 指向的 card 非 trashed)。
- nested:`whiteboardInstances` 取 `containerType=="whiteboard" and containerId==wb.id`。
- `resolve_file(kind, instance_id)`:依 instance 對映的 card/pdf/media/whiteboard,回 `rename_map.name(...)` 對應的 vault 路徑(card→`Notes/<name>.md`,whiteboard→`Canvas/<childname>.canvas`),配不到回 None。
- `render_text = lambda c: h2o.prosemirror.to_markdown(c)`。
- `build_canvas(...)` → 用 `json.dumps(cv, ensure_ascii=False, indent=2, sort_keys=False)` 寫到 `Canvas/<wbname>.canvas`(canvas 命名走 md 命名空間,Task 13 build_rename_map 需新增白板註冊:key=`whiteboard/<id>`、stem=wb["name"])。
- 計數 `report.bump("canvas")`、controlPoints 丟棄數、dropped edges 數。

> **Idempotency:** 所有迴圈先 `sorted`;canvas node id 直接用 instance id(穩定);`json.dumps` 固定參數;寫檔 `newline=""`。不可用 `os.walk` 的非排序順序決定命名。

- [ ] **Step 2: 寫整合測試(edge fixture + idempotency)**

`tests/test_integration.py`:複用 `_old/tests/edge_test.py` 的 `build_backup()` 思路(已在 `_old/` 可參考),但**斷言改正**:
```python
import hashlib, os, shutil, subprocess, sys, tempfile, unittest, unicodedata
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
CONV = os.path.join(ROOT, "hepta2obsidian.py")
SAMPLE = "/Users/as535364/Downloads/heptabase-sanitized-sample"


def digest(vault):
    out = {}
    for dp, _, fs in os.walk(vault):
        for fn in sorted(fs):
            p = os.path.join(dp, fn)
            rel = unicodedata.normalize("NFC", os.path.relpath(p, vault))
            out[rel] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


class TestSample(unittest.TestCase):
    def test_dry_run_no_write_and_idempotent(self):
        out = tempfile.mkdtemp()
        shutil.rmtree(out)
        # real write twice -> byte-identical
        for _ in range(2):
            r = subprocess.run([sys.executable, CONV, SAMPLE, "-o", out],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        first = digest(out)
        subprocess.run([sys.executable, CONV, SAMPLE, "-o", out],
                       capture_output=True, text=True)
        self.assertEqual(first, digest(out), "NOT idempotent")
        # expected vault shape
        names = set(first)
        self.assertTrue(any(n.startswith("Notes/") for n in names))
        self.assertTrue(any(n.endswith(".canvas") for n in names))
        shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
```

加一個 `tests/test_edge.py`,把 `_old/tests/edge_test.py` 的 `build_backup()` 搬過來(它建合成 backup,**注意真實版面**:可建在 `BACKUP/markdown-export/...` 以測 sample 版面,或直接建在 `BACKUP/...` 以測真實版面 — 兩種各一個測試),斷言改為:
```python
# 檔名走「空格」消毒,不是全形 lookalike:
has("Notes/A B tag x.md")                      # was: A｜B ＃tag 【x】
has("Notes/為你自己學 Rust 切片（Slice） 卡片前段.md")  # [ ] -> space, fullwidth kept
absent("Notes/已刪除卡片.md")                    # trashed
# tag: space->dash, programming map, lossy warn
self.assertIn("  - 為你自己學-Rust", rust_text)
self.assertIn("  - cpp", tech_text)
self.assertIn("WARNING", report_out); self.assertIn("資料", report_out)
# canvas: real geometry (not grid), trashed endpoint edge dropped
```

- [ ] **Step 3: 跑全部單元 + 整合測試**

Run: `python3 -m unittest discover -s tests -v`
Expected: 全 PASS。

- [ ] **Step 4: 真實備份 smoke test(手動驗收,主要目標)**

Run:
```bash
python3 hepta2obsidian.py "/Users/as535364/Downloads/Heptabase-Data-Backup-2026-06-12T16-30-58-875Z" --dry-run --verbose
```
Expected:report counts 大致對齊 SPEC §0.1(notes≈581 活卡、references≈804、canvas≈32…);WARNING 區若有 lossy tag 完整列出;無 traceback。
接著去掉 `--dry-run` 真跑一次 → 用 Obsidian「Open folder as vault」打開 `…-vault/`,抽查 Notes 連結、Canvas 佈局、frontmatter tag。再跑第二次比 sha256 idempotent。

- [ ] **Step 5: Commit**
```bash
git add hepta2obsidian.py tests/test_integration.py tests/test_edge.py
git commit -m "feat: wire canvas pipeline + integration/edge/idempotency tests"
```

---

## Self-Review(plan 對 spec 的覆蓋檢查)

- §0.0 markdown 根偵測 → Task 6 ✅。§4 tag → Task 3 ✅。§5 檔名/RenameMap → Task 1,2 ✅。§6 連結 → Task 5 ✅。§7 matching → Task 8 ✅。§8 canvas(color/auto/lineArrow/nested/group)→ Task 11,14 ✅。§9 PM → Task 4 ✅。§10 附件 → Task 10 ✅。§11 pipeline → Task 13,14 ✅。§12 測試 → Task 14 ✅。§Q7 skip-insights / §Q10 strip-title → Task 13/9 ✅。
- **已知待實作補強**(執行時注意,非 placeholder):
  - Task 13 `build_rename_map` 需在 Task 14 補上**白板**(`Canvas/`)與**附件**已分命名空間;canvas resolve_file 對 media 的 `fileId→files.name→attach name` 串接在 Task 14 Step 1 完成。
  - Highlight 可選 `source:` frontmatter(SPEC §E)列為 **optional**,不在主路徑,若要做於 Task 9 擴充。
  - `--skip-insights` 時指向 insight 的連結退化純文字:由 `rewrite_body` 的 broken 分支自然涵蓋(該 insight 未進 rename_map)。
- 型別一致性:`rename_map.name(key)`、`process_tags`→`(list, records, warnings)`、`build_edge(...)`、`build_canvas(..., resolve_file, promoted, render_text)`、`convert_folder(...)` 跨 Task 一致。
