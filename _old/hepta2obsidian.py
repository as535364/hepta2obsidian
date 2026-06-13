#!/usr/bin/env python3
"""hepta2obsidian — convert a Heptabase "Export all data" backup into an Obsidian vault.

Usage:
    python3 hepta2obsidian.py BACKUP_DIR [-o OUTPUT_VAULT] [--dry-run] [--verbose]
                              [--strip-title-heading] [--skip-insights]

BACKUP_DIR must contain `markdown-export/` (rendered notes, primary source for
note bodies) and `All-Data.json` (raw DB; the only source of whiteboard
geometry / connections / sections).

Vault layout (Zettelkasten, folders by note *function*, flat inside):
    Notes/        cards (permanent notes)
    Journal/      daily notes YYYY-MM-DD.md
    References/   highlights (literature notes)
    Canvas/       whiteboards as Obsidian .canvas
    Attachments/  every PDF / image / video / audio binary
    Inbox/        AI insights (fleeting notes) + text elements that other
                  notes link to (kept only to avoid breaking those links)

Key design decisions (confirmed with the owner):
  * Highlights stay standalone notes (References/); embeds keep working 1:1.
  * Tags stay in frontmatter only. If All-Data.json shows a tag hierarchy
    (parentTagId), tag names are rewritten to Obsidian nested tags a/b.
  * Text elements are inlined into the canvas as text nodes; a note file is
    emitted only when some other note links to the element.
  * Insights go to Inbox/ (drop them entirely with --skip-insights).

Assumptions / behaviour worth knowing (see README.md for the full list):
  * Filenames are NEVER reconstructed from titles. The actual link-target
    strings found in the export are URL-decoded, resolved, and used as the
    source-of-truth keys of one global old-path -> new-name map (SCHEMA.md
    "Filename & title edge cases").
  * Canvas nodes need a JSON-object -> exported-file match (JSON only stores
    titles). Matching tries: exact stem, collision suffix "title N",
    export-side truncation (stem is a prefix), and an illegal-char-stripped
    loose key. Unmatched objects degrade to canvas *text* nodes rendered from
    ProseMirror, and are counted in the report.
  * isTrashed objects (and instances pointing at them) are skipped.
  * Fullwidth CJK punctuation and the arrow `→` are legal and KEPT in
    filenames; only OS/Obsidian-illegal ASCII (\\ / : * ? " < > |) and
    wikilink-breaking (# ^ [ ]) chars are replaced by fullwidth lookalikes.
  * connection controlPoints cannot be expressed in Obsidian Canvas and are
    dropped (counted in the report).
  * Re-running is idempotent for unchanged input (deterministic names and
    content; files are overwritten in place). The converter never deletes
    files, so after the *source* changes, convert into a fresh -o directory.

Python 3.9+, standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import shutil
import sys
import unicodedata
from urllib.parse import unquote

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

EXPORT_DIRNAME = "markdown-export"
ALLDATA_FILENAME = "All-Data.json"

SRC_CARDS = "Card Library"
SRC_JOURNAL = "Journal"
SRC_HIGHLIGHT = "Highlight"
SRC_INSIGHT = "Insight"
SRC_WHITEBOARD = "Whiteboard"
SRC_TEXTELEM = "Text Element"

DST_NOTES = "Notes"
DST_JOURNAL = "Journal"
DST_REFS = "References"
DST_CANVAS = "Canvas"
DST_ATTACH = "Attachments"
DST_INBOX = "Inbox"

# Illegal on some OS / inside Obsidian filenames, plus chars that break
# [[wikilinks]]. Replaced by fullwidth lookalikes (legal, reversible-ish).
FULLWIDTH = {
    "\\": "＼", "/": "／", ":": "：", "*": "＊", "?": "？",
    '"': "＂", "<": "＜", ">": "＞", "|": "｜",
    "#": "＃", "^": "＾", "[": "【", "]": "】",
}
# Heptabase's own export sanitization is unknown in detail; for *matching*
# JSON titles to exported filenames we strip illegal ASCII *and* the fullwidth
# lookalikes from both sides (a title may be stored halfwidth in the DB while
# the exported filename carries a fullwidth replacement, or vice versa).
LOOSE_STRIP_RE = re.compile(r'[\\/:*?"<>|#^\[\]＼／：＊？＂＜＞｜＃＾【】]')

MAX_STEM_BYTES = 200  # APFS/NTFS limit is 255 bytes per component; stay below

# Heptabase object/section colors -> Obsidian canvas preset colors "1".."6".
CANVAS_COLOR = {
    "red": "1", "pink": "1",
    "orange": "2", "brown": "2",
    "yellow": "3",
    "green": "4",
    "cyan": "5", "blue": "5",
    "purple": "6",
}

ARROW_SEP = " → "  # source → snippet separator in Highlight filenames

MD_EXTS = {".md"}


def nfc(s: str) -> str:
    """NFC-normalize (macOS filesystems hand back NFD names)."""
    return unicodedata.normalize("NFC", s)


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

class Report:
    """Counters + capped detail lists for the final summary / dry-run output."""

    MAX_DETAILS = 30

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.details: dict[str, list[str]] = {}

    def count(self, key: str, n: int = 1) -> None:
        self.counts[key] = self.counts.get(key, 0) + n

    def detail(self, key: str, msg: str) -> None:
        self.count(key)
        lst = self.details.setdefault(key, [])
        if len(lst) < self.MAX_DETAILS:
            lst.append(msg)

    def print(self, verbose: bool) -> None:
        print("\n=== hepta2obsidian report ===")
        for key in sorted(self.counts):
            print(f"  {key}: {self.counts[key]}")
            if key in self.details:
                shown = self.details[key]
                limit = len(shown) if (verbose or "WARNING" in key) else min(len(shown), 10)
                for msg in shown[:limit]:
                    print(f"      - {msg}")
                hidden = self.counts[key] - limit
                if hidden > 0:
                    print(f"      … (+{hidden} more{'' if verbose else ', use --verbose'})")


# ---------------------------------------------------------------------------
# ProseMirror helpers (All-Data.json rich text)
# ---------------------------------------------------------------------------

def pm_load(value):
    """content/note/highlight/description fields hold a ProseMirror doc,
    usually JSON-encoded as a string but sometimes already an object."""
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (json.JSONDecodeError, ValueError):
            return None
    return value if isinstance(value, dict) else None


def pm_to_text(node) -> str:
    """Plain text of a ProseMirror tree (for titles, labels, matching)."""
    out: list[str] = []

    def walk(n):
        if isinstance(n, dict):
            t = n.get("type")
            if t == "text":
                out.append(n.get("text", ""))
            elif t == "hard_break":
                out.append("\n")
            else:
                kids = n.get("content") or []
                for i, k in enumerate(kids):
                    if i and isinstance(k, dict) and k.get("type") not in ("text", "hard_break"):
                        out.append("\n")
                    walk(k)
        elif isinstance(n, list):
            for k in n:
                walk(k)

    walk(node)
    return "".join(out)


def _pm_inline(nodes) -> str:
    """Render inline content (text runs with marks) to Markdown."""
    out: list[str] = []
    for n in nodes or []:
        t = n.get("type")
        if t == "text":
            txt = n.get("text", "")
            href = None
            strong = False
            for m in n.get("marks") or []:
                mt = m.get("type")
                if mt == "strong":
                    strong = True
                elif mt == "link":
                    href = (m.get("attrs") or {}).get("href")
                # `color` and other cosmetic marks are dropped
            if strong:
                txt = f"**{txt}**"
            if href:
                txt = f"[{txt}]({href})"
            out.append(txt)
        elif t == "hard_break":
            out.append("\n")
        elif t == "image":
            attrs = n.get("attrs") or {}
            src = attrs.get("src") or ""
            out.append(f"![{attrs.get('alt') or ''}]({src})")
        else:  # unknown inline node: degrade to its text
            out.append(pm_to_text(n))
    return "".join(out)


def pm_to_markdown(doc, indent: int = 0) -> str:
    """Best-effort block renderer, used ONLY for content that has no rendered
    markdown-export counterpart: canvas text nodes, connection labels and
    text-node fallbacks. Heptabase list items are flat nodes but may carry
    nested children; both shapes are handled."""
    if not isinstance(doc, dict):
        return ""
    lines: list[str] = []
    pad = "    " * indent
    num = 0
    for node in doc.get("content") or []:
        t = node.get("type")
        attrs = node.get("attrs") or {}
        kids = node.get("content") or []
        inline_kids = [k for k in kids if k.get("type") in ("text", "hard_break", "image") or "content" not in k]
        block_kids = [k for k in kids if k not in inline_kids]
        if t != "numbered_list_item":
            num = 0
        if t == "heading":
            level = attrs.get("level") or 1
            lines.append(f"{pad}{'#' * max(1, min(6, level))} {_pm_inline(kids)}")
        elif t == "paragraph":
            lines.append(pad + _pm_inline(kids))
        elif t in ("bullet_list_item", "numbered_list_item", "todo_list_item"):
            if t == "bullet_list_item":
                marker = "- "
            elif t == "numbered_list_item":
                num += 1
                marker = f"{attrs.get('order') or num}. "
            else:
                marker = "- [x] " if attrs.get("checked") else "- [ ] "
            body = _pm_inline(inline_kids).replace("\n", "\n" + pad + " " * len(marker))
            lines.append(f"{pad}{marker}{body}")
            for bk in block_kids:  # nested list items, if Heptabase nests them
                sub = pm_to_markdown({"type": "doc", "content": [bk]}, indent + 1)
                if sub:
                    lines.append(sub)
        elif t == "code_block":
            lang = attrs.get("params") or ""
            lines.append(f"{pad}```{lang}\n{pm_to_text(node)}\n{pad}```")
        elif t == "blockquote":
            inner = pm_to_markdown({"type": "doc", "content": kids}, 0)
            lines.append("\n".join(pad + "> " + l for l in inner.splitlines()) or pad + ">")
        elif t == "image":
            lines.append(pad + _pm_inline([node]))
        else:  # unknown block node: degrade to plain text
            txt = pm_to_text(node)
            if txt:
                lines.append(pad + txt)
    return "\n\n".join(l for l in lines if l.strip() or l == "")


# ---------------------------------------------------------------------------
# Filename sanitization & dedupe
# ---------------------------------------------------------------------------

def sanitize_stem(name: str) -> str:
    """Make a filename stem safe for Obsidian + macOS/Windows/Linux.

    Policy (uniform, applied once per target via the global rename map):
    fullwidth CJK punctuation and `→` are kept; illegal/wikilink-breaking
    ASCII is swapped for fullwidth lookalikes; length capped in bytes.
    """
    name = nfc(name)
    name = "".join(FULLWIDTH.get(c, c) for c in name)
    name = "".join(c if (c == "\t" or unicodedata.category(c)[0] != "C") else " " for c in name)
    name = re.sub(r"\s+", " ", name).strip()
    name = name.strip(". ")  # Windows: no trailing dots/spaces; also no leading dot (hidden)
    if not name:
        name = "Untitled"
    raw = name.encode("utf-8")
    if len(raw) > MAX_STEM_BYTES:
        cut = raw[:MAX_STEM_BYTES]
        while cut:
            try:
                name = cut.decode("utf-8").rstrip(". ")
                break
            except UnicodeDecodeError:
                cut = cut[:-1]
        name = name or "Untitled"
    return name


# Common programming-language / framework tag names that contain ASCII chars
# Obsidian rejects in tags (`+ # .`). Mapped to conventional clean forms rather
# than being mangled (`C++` -> `C`). Keys match the WHOLE tag, case-insensitively.
# Extend this for your own stack; any blocked tag NOT listed here is still
# sanitized but FLAGGED in the report (see _rewrite_tags / sanitize_tag).
PROGRAMMING_TAG_MAP = {
    "c++": "cpp", "c#": "csharp", "f#": "fsharp", "q#": "qsharp",
    "objective-c": "objective-c", "objective-c++": "objcpp",
    ".net": "dotnet", ".net-core": "dotnet-core", ".net-framework": "dotnet-framework",
    "asp.net": "aspnet", "asp.net-core": "aspnet-core",
    "node.js": "nodejs", "next.js": "nextjs", "nuxt.js": "nuxtjs",
    "vue.js": "vuejs", "react.js": "reactjs", "angular.js": "angularjs",
    "ember.js": "emberjs", "express.js": "expressjs", "backbone.js": "backbonejs",
    "three.js": "threejs", "d3.js": "d3js", "socket.io": "socketio",
    "c++11": "cpp11", "c++14": "cpp14", "c++17": "cpp17", "c++20": "cpp20", "c++23": "cpp23",
}


def _has_blocked_ascii(s: str) -> bool:
    """True if s holds an ASCII punctuation/symbol Obsidian rejects in a tag
    (something sanitize_tag would silently drop), `_ - /` excepted."""
    return any("!" <= ch <= "~" and ch not in "-_/"
               and unicodedata.category(ch)[0] in ("P", "S") for ch in s)


def sanitize_tag(name: str) -> str:
    """Strip a tag down to what Obsidian (>= 1.4) accepts.

    Obsidian's parser takes letters, digits, `_`, `-`, `/` (nesting) and most
    non-ASCII Unicode (CJK, fullwidth punctuation, emoji), but rejects spaces
    and ASCII punctuation/symbols (`# + . & ( ) %` …). We drop a stray leading
    '#', remove whitespace (`為你自己學 Rust` -> `為你自己學Rust`), keep `_ - /`
    and all non-ASCII, and DROP blocked ASCII chars. Dropping is lossy
    (`C++` -> `C`), so callers map known names via PROGRAMMING_TAG_MAP first and
    warn (via _has_blocked_ascii) for anything blocked that isn't mapped.
    Returns '' if nothing usable remains."""
    out = []
    for ch in nfc(name).strip().lstrip("#"):
        cat = unicodedata.category(ch)
        if ch in "-_/":
            out.append(ch)                          # tag-legal ASCII punctuation
        elif cat[0] in ("Z", "C"):
            continue                                # whitespace / control: drop
        elif "!" <= ch <= "~" and cat[0] in ("P", "S"):
            continue                                # blocked ASCII punct/symbol: drop (lossy)
        else:
            out.append(ch)                          # letters, digits, CJK, fullwidth, emoji
    return "".join(out).strip("-/")


# CommonMark: a backslash before ASCII punctuation is an escape. Heptabase
# escapes `[` `]` (and `#`, `*`, …) in rendered titles/links. Used ONLY for
# matching and alias text — never to alter a note body, since Obsidian renders
# the escapes itself and the body should stay byte-faithful to the export.
MD_ESCAPE_RE = re.compile(r"\\([\\`*_{}\[\]()#+.!>~|-])")


def unescape_md(s: str) -> str:
    return MD_ESCAPE_RE.sub(r"\1", s)


class NameAllocator:
    """Vault-wide unique-name allocation.

    Obsidian shortest-path wikilinks resolve by *basename* across the whole
    vault, so .md stems get one global namespace and attachment filenames
    (with extension) another. Collisions get a deterministic " 1", " 2", …
    suffix; processing order is sorted, so re-runs allocate identically.
    """

    def __init__(self, report: Report) -> None:
        self.report = report
        self.taken: dict[str, set[str]] = {"note": set(), "attach": set()}

    def alloc(self, kind: str, stem: str, ext: str, source_hint: str) -> str:
        pool = self.taken[kind]
        key = stem.casefold() + ext.casefold()
        if key not in pool:
            pool.add(key)
            return stem + ext
        i = 1
        while True:
            cand = sanitize_stem(f"{stem} {i}")
            key = cand.casefold() + ext.casefold()
            if key not in pool:
                pool.add(key)
                self.report.detail("names: collisions deduped",
                                   f"{source_hint} -> {cand}{ext}")
                return cand + ext
            i += 1


# ---------------------------------------------------------------------------
# All-Data.json indexes
# ---------------------------------------------------------------------------

class Db:
    """Typed-ish access to All-Data.json with isTrashed filtering."""

    def __init__(self, data: dict, report: Report) -> None:
        self.report = report

        # trashed rows are kept around so their exported files (if any) can be
        # claimed and excluded from the vault
        self.trashed_rows: dict[str, list[dict]] = {}

        def live(key: str) -> list[dict]:
            rows = data.get(key) or []
            keep = [r for r in rows if not r.get("isTrashed")]
            self.trashed_rows[key] = [r for r in rows if r.get("isTrashed")]
            if len(rows) - len(keep):
                report.count(f"skipped trashed: {key}", len(rows) - len(keep))
            return keep

        self.cards = {c["id"]: c for c in live("cardList") if c.get("id")}
        self.journals = {j["date"]: j for j in (data.get("journalList") or []) if j.get("date")}
        self.whiteboards = {w["id"]: w for w in live("whiteBoardList") if w.get("id")}
        self.pdf_cards = {p["id"]: p for p in live("pdfCards")}
        self.web_cards = {w["id"]: w for w in live("webCards")}
        self.highlights = {h["id"]: h for h in live("highlightElements")}
        self.insights = {i["id"]: i for i in (data.get("insights") or [])}
        self.files = {f["id"]: f for f in (data.get("files") or [])}
        self.media_cards = {m["id"]: m for m in live("mediaCards")}

        # --- tags: build full nested names parent/child (cycle-safe) --------
        tags = {t["id"]: t for t in (data.get("tagList") or [])}
        self.tag_fullname: dict[str, str] = {}
        for tid, t in tags.items():
            parts, seen, cur = [], set(), t
            while cur is not None and cur.get("id") not in seen:
                seen.add(cur["id"])
                parts.append((cur.get("name") or "").strip())
                cur = tags.get(cur.get("parentTagId"))
            self.tag_fullname[tid] = "/".join(p for p in reversed(parts) if p)
        self.has_tag_hierarchy = any(t.get("parentTagId") for t in tags.values())
        # plain name -> full nested name (for frontmatter rewriting)
        self.tag_nested_by_name = {
            (tags[tid].get("name") or ""): full
            for tid, full in self.tag_fullname.items()
            if "/" in full
        }

        # --- per-whiteboard buckets -----------------------------------------
        def by_wb(key: str) -> dict[str, list[dict]]:
            out: dict[str, list[dict]] = {}
            for r in data.get(key) or []:
                out.setdefault(r.get("whiteboardId"), []).append(r)
            return out

        self.card_instances = by_wb("cardInstances")
        self.pdf_instances = by_wb("pdfCardInstances")
        self.text_elements = by_wb("textElements")
        self.media_elements = by_wb("mediaElements")
        self.media_card_instances = by_wb("mediaCardInstances")
        self.highlight_instances = by_wb("highlightElementInstances")
        self.web_instances = by_wb("webCardInstances")
        self.insight_instances = by_wb("insightInstances")
        self.journal_instances = by_wb("journalInstances")
        self.sections = by_wb("sections")
        self.connections = by_wb("connections")

        # whiteboardInstances: record = "whiteboard <whiteboardId> placed as a
        # card inside container <containerId>" (containerType 'whiteboard').
        # For board B's canvas we therefore take records with containerId == B.
        self.wb_instances_by_container: dict[str, list[dict]] = {}
        for r in data.get("whiteboardInstances") or []:
            if r.get("containerType") == "whiteboard" and r.get("containerId"):
                self.wb_instances_by_container.setdefault(r["containerId"], []).append(r)


# ---------------------------------------------------------------------------
# markdown-export inventory
# ---------------------------------------------------------------------------

class ExportFile:
    __slots__ = ("rel", "abspath", "folder", "name", "stem", "ext", "is_md")

    def __init__(self, rel: str, abspath: str) -> None:
        self.rel = rel                      # NFC, posix-style, relative to export root
        self.abspath = abspath              # original FS path (possibly NFD)
        parts = rel.split("/")
        self.folder = parts[0] if len(parts) > 1 else ""
        self.name = parts[-1]
        self.stem, self.ext = os.path.splitext(self.name)
        self.is_md = self.ext.lower() in MD_EXTS


def scan_export(export_root: str, report: Report) -> dict[str, ExportFile]:
    """Walk markdown-export/ and key every file by NFC posix relpath."""
    inv: dict[str, ExportFile] = {}
    for dirpath, dirnames, filenames in os.walk(export_root):
        dirnames.sort()
        for fn in sorted(filenames):
            if fn in (".DS_Store",) or fn.startswith("._"):
                continue
            ap = os.path.join(dirpath, fn)
            rel = os.path.relpath(ap, export_root).replace(os.sep, "/")
            rel = nfc(rel)
            if rel in inv:
                report.detail("export: duplicate path after NFC", rel)
                continue
            inv[rel] = ExportFile(rel, ap)
    report.count("export: files found", len(inv))
    return inv


FRONTMATTER_RE = re.compile(r"\A---[ \t]*\n(.*?\n)---[ \t]*\n", re.S)


def split_frontmatter(text: str) -> tuple[str, str]:
    """Return (frontmatter_block_including_fences_or_empty, body)."""
    m = FRONTMATTER_RE.match(text)
    if not m:
        return "", text
    return text[: m.end()], text[m.end():]


# ---------------------------------------------------------------------------
# Link scanning & rewriting
# ---------------------------------------------------------------------------

# link text may contain backslash-escaped brackets (`\[…\]`, Heptabase escapes
# them in rendered titles) and one level of literal [brackets] — titles do both
MDLINK_RE = re.compile(r"(!?)\[((?:\\.|[^\[\]]|\[[^\]]*\])*)\]\(([^()]+)\)")
WIKILINK_RE = re.compile(r"(!?)\[\[([^\[\]]+)\]\]")
# fenced code blocks and inline code spans must not have their links rewritten
CODE_SEGMENT_RE = re.compile(r"(^```.*?^```[ \t]*$|`[^`\n]*`)", re.S | re.M)
EXTERNAL_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")  # http:, https:, mailto:, file: …


def resolve_target(raw_target: str, src_rel: str) -> str | None:
    """URL-decode a link target and resolve it relative to the source file's
    folder; returns an NFC posix relpath inside the export, or None if the
    target is external / escapes the export root."""
    target = raw_target.strip()
    if not target or EXTERNAL_RE.match(target) or target.startswith(("#", "//")):
        return None
    target = target.split("#", 1)[0]  # drop anchors (Heptabase doesn't emit them)
    if not target:
        return None
    target = unquote(target)
    base = posixpath.dirname(src_rel)
    resolved = posixpath.normpath(posixpath.join(base, target))
    if resolved.startswith(".."):
        return None
    return nfc(resolved)


def iter_link_targets(body: str, src_rel: str):
    """Yield resolved export-relative targets of every internal link/embed."""
    for chunk_is_code, chunk in _split_code(body):
        if chunk_is_code:
            continue
        for m in MDLINK_RE.finditer(chunk):
            t = resolve_target(m.group(3), src_rel)
            if t:
                yield t
        for m in WIKILINK_RE.finditer(chunk):
            inner = m.group(2).split("|", 1)[0]
            t = resolve_target(inner, src_rel)
            if t:
                yield t


def _split_code(text: str):
    """Yield (is_code, chunk) pairs, code fences / inline code separated out."""
    pos = 0
    for m in CODE_SEGMENT_RE.finditer(text):
        if m.start() > pos:
            yield False, text[pos:m.start()]
        yield True, m.group(0)
        pos = m.end()
    if pos < len(text):
        yield False, text[pos:]


class LinkRewriter:
    """Rewrites every internal link/embed through the global rename map."""

    def __init__(self, rename: dict[str, str], report: Report) -> None:
        self.rename = rename  # export relpath (NFC) -> vault relpath, or "" if dropped
        self.report = report

    # -- helpers -----------------------------------------------------------
    def _wikilink(self, vault_rel: str, alias: str | None, embed: bool) -> str:
        name = posixpath.basename(vault_rel)
        stem, ext = posixpath.splitext(name)
        ref = stem if ext.lower() == ".md" else name  # attachments/canvas keep extension
        alias = (alias or "").strip()
        # drop the alias when it only differs by our filename sanitization
        # (e.g. text "A|B" vs stem "A｜B"), otherwise make it wikilink-safe
        if alias and alias != ref and sanitize_stem(alias) != ref:
            alias = "".join(FULLWIDTH.get(c, c) if c in "|[]#^" else c for c in alias)
            ref = f"{ref}|{alias}"
        return ("!" if embed else "") + f"[[{ref}]]"

    def _lookup(self, raw_target: str, src_rel: str):
        resolved = resolve_target(raw_target, src_rel)
        if resolved is None:
            return None, None  # external — leave untouched
        if resolved in self.rename:
            return resolved, self.rename[resolved]
        return resolved, None  # internal but unknown

    # -- public ------------------------------------------------------------
    def rewrite(self, body: str, src_rel: str) -> str:
        out: list[str] = []
        for is_code, chunk in _split_code(body):
            if is_code:
                out.append(chunk)
                continue

            def md_sub(m: re.Match) -> str:
                bang, text, target = m.group(1), m.group(2), m.group(3)
                resolved, vault_rel = self._lookup(target, src_rel)
                if resolved is None:
                    return m.group(0)
                if vault_rel is None:
                    self.report.detail("links: unresolved target",
                                       f"{src_rel}: {unquote(target.strip())}")
                    return m.group(0)
                if vault_rel == "":
                    self.report.detail("links: target dropped by policy, unlinked",
                                       f"{src_rel}: {resolved}")
                    return text  # degrade to plain text
                alias = unescape_md(text)  # `\[t\]` -> `[t]` before aliasing
                if alias.lower().endswith(".md"):
                    alias = alias[:-3]
                self.report.count("links: rewritten")
                return self._wikilink(vault_rel, alias, embed=bool(bang))

            def wiki_sub(m: re.Match) -> str:
                bang, inner = m.group(1), m.group(2)
                target, _, alias = inner.partition("|")
                resolved, vault_rel = self._lookup(target, src_rel)
                if resolved is None:
                    return m.group(0)  # external or unparsable — leave untouched
                if vault_rel is None:
                    # Heptabase embeds always carry a folder ("../X/" or
                    # "<wb>-assets/"); a slash-less target that doesn't resolve
                    # is already a plain vault wikilink, not an export path.
                    if "/" in target:
                        self.report.detail("links: unresolved target", f"{src_rel}: {target}")
                    return m.group(0)
                if vault_rel == "":
                    self.report.detail("links: target dropped by policy, unlinked",
                                       f"{src_rel}: {resolved}")
                    return alias or posixpath.splitext(posixpath.basename(resolved))[0]
                self.report.count("links: rewritten")
                return self._wikilink(vault_rel, alias or None, embed=bool(bang))

            # wikilinks first: the md-link pass below *produces* [[wikilinks]]
            # which must not be re-examined by the wikilink pass
            chunk = WIKILINK_RE.sub(wiki_sub, chunk)
            chunk = MDLINK_RE.sub(md_sub, chunk)
            out.append(chunk)
        return "".join(out)


# ---------------------------------------------------------------------------
# JSON object -> exported file matching (for canvas nodes)
# ---------------------------------------------------------------------------

class FolderMatcher:
    """Match a JSON title to an actual exported filename in one folder.

    SCHEMA.md rule 1 forbids *reconstructing* names from titles; instead we
    pick among names that really exist on disk. Strategies, in order:
      1. exact stem match,
      2. Heptabase collision suffix: "<title> <N>",
      3. export-side truncation: stem is a prefix of the title (long titles),
      4. loose match with illegal chars stripped from both sides.
    Each file is claimed at most once (deterministic: callers iterate sorted).
    """

    def __init__(self, files: list[ExportFile]) -> None:
        self.by_stem: dict[str, list[ExportFile]] = {}
        self.by_loose: dict[str, list[ExportFile]] = {}
        self.claimed: set[str] = set()
        for f in sorted(files, key=lambda x: x.rel):
            self.by_stem.setdefault(nfc(f.stem), []).append(f)
            self.by_loose.setdefault(self._loose(f.stem), []).append(f)
        self.sorted_stems = sorted(self.by_stem)

    @staticmethod
    def _loose(s: str) -> str:
        s = LOOSE_STRIP_RE.sub("", nfc(s))
        return re.sub(r"\s+", " ", s).strip().casefold()

    def _take(self, candidates: list[ExportFile]) -> ExportFile | None:
        for f in candidates:
            if f.rel not in self.claimed:
                self.claimed.add(f.rel)
                return f
        return None

    def match(self, title: str) -> ExportFile | None:
        title = nfc((title or "").strip())
        if not title:
            return None
        hit = self._take(self.by_stem.get(title, []))
        if hit:
            return hit
        suffix_re = re.compile(re.escape(title) + r" \d+$")
        for stem in self.by_stem:
            if stem.startswith(title) and suffix_re.match(stem):
                hit = self._take(self.by_stem[stem])
                if hit:
                    return hit
        # export-side truncation: pick the longest stem that prefixes the title
        for stem in sorted(self.by_stem, key=len, reverse=True):
            if len(stem) >= 8 and title.startswith(stem):
                hit = self._take(self.by_stem[stem])
                if hit:
                    return hit
        return self._take(self.by_loose.get(self._loose(title), []))


# ---------------------------------------------------------------------------
# Converter
# ---------------------------------------------------------------------------

class Converter:
    def __init__(self, backup_dir: str, out_dir: str, *, dry_run: bool,
                 strip_title_heading: bool, skip_insights: bool, report: Report) -> None:
        self.backup_dir = backup_dir
        self.out_dir = out_dir
        self.dry_run = dry_run
        self.strip_title_heading = strip_title_heading
        self.skip_insights = skip_insights
        self.report = report

        self.export_root = self._find_export_root()
        self.db = self._load_db()
        self.inv = scan_export(self.export_root, report) if self.export_root else {}

        self.alloc = NameAllocator(report)
        self.rename: dict[str, str] = {}      # export rel -> vault rel ("" = dropped)
        self.canvas_path: dict[str, str] = {} # whiteboard id -> vault rel of .canvas
        self.rewriter: LinkRewriter | None = None
        self.link_targets: set[str] = set()   # every internal link target seen in bodies

        # JSON object id -> matched ExportFile / vault rel path
        self.obj_file: dict[str, ExportFile] = {}
        self.obj_vault: dict[str, str] = {}
        self.wb_mdfile: dict[str, ExportFile] = {}   # whiteboard id -> its exported .md
        self.dropped_trashed: set[str] = set()       # export rels claimed by trashed objects

    # -- bootstrap ----------------------------------------------------------
    def _find_export_root(self) -> str | None:
        cand = os.path.join(self.backup_dir, EXPORT_DIRNAME)
        if os.path.isdir(cand):
            return cand
        # tolerate a backup where the six folders sit at the top level
        if os.path.isdir(os.path.join(self.backup_dir, SRC_CARDS)):
            return self.backup_dir
        self.report.detail("warning", f"no {EXPORT_DIRNAME}/ found — note conversion skipped")
        return None

    def _load_db(self) -> Db | None:
        path = os.path.join(self.backup_dir, ALLDATA_FILENAME)
        if not os.path.isfile(path):
            self.report.detail("warning", f"no {ALLDATA_FILENAME} — canvases cannot be generated")
            return None
        with open(path, encoding="utf-8-sig") as fh:
            return Db(json.load(fh), self.report)

    # -- helpers ------------------------------------------------------------
    def _read(self, f: ExportFile) -> str:
        with open(f.abspath, encoding="utf-8-sig", errors="replace") as fh:
            return fh.read()

    def _write_text(self, vault_rel: str, content: str) -> None:
        if self.dry_run:
            return
        path = os.path.join(self.out_dir, vault_rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)

    def _copy(self, f: ExportFile, vault_rel: str) -> None:
        if self.dry_run:
            return
        path = os.path.join(self.out_dir, vault_rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        shutil.copy2(f.abspath, path)

    def files_in(self, folder: str, md: bool | None = None) -> list[ExportFile]:
        out = [f for f in self.inv.values() if f.folder == folder]
        if md is not None:
            out = [f for f in out if f.is_md is md]
        # exclude whiteboard asset subfolder files when listing Whiteboard .md
        if folder == SRC_WHITEBOARD:
            out = [f for f in out if "/" not in f.rel[len(folder) + 1:]]
        return sorted(out, key=lambda f: f.rel)

    def asset_files(self) -> list[ExportFile]:
        """Binaries: non-.md in Card Library + everything under *-assets/."""
        out = []
        for f in self.inv.values():
            if f.folder == SRC_CARDS and not f.is_md:
                out.append(f)
            elif f.folder == SRC_WHITEBOARD and "/" in f.rel[len(SRC_WHITEBOARD) + 1:]:
                out.append(f)
        return sorted(out, key=lambda f: f.rel)

    # =======================================================================
    # Phase A — scan all bodies for link targets (drives text-element keeping)
    # =======================================================================
    def scan_links(self) -> None:
        for f in sorted(self.inv.values(), key=lambda x: x.rel):
            if not f.is_md or f.folder == SRC_WHITEBOARD:
                continue  # whiteboard .md is replaced by .canvas; its listing
                          # links must not force text elements into the vault
            _, body = split_frontmatter(self._read(f))
            for t in iter_link_targets(body, f.rel):
                self.link_targets.add(t)

    # =======================================================================
    # Phase B — global rename map (SCHEMA rules 1–5)
    # =======================================================================
    def build_rename_map(self) -> None:
        def put(f: ExportFile, dst_folder: str, kind: str, drop: bool = False) -> None:
            if f.rel in self.dropped_trashed:
                self.rename[f.rel] = ""
                self.report.detail("skipped trashed: exported files", f.rel)
                return
            if drop:
                self.rename[f.rel] = ""
                return
            ext = f.ext if not f.is_md else ".md"
            name = self.alloc.alloc(kind, sanitize_stem(f.stem), ext, f.rel)
            self.rename[f.rel] = f"{dst_folder}/{name}"

        for f in self.files_in(SRC_CARDS, md=True):
            put(f, DST_NOTES, "note")
        for f in self.files_in(SRC_JOURNAL, md=True):
            put(f, DST_JOURNAL, "note")
        for f in self.files_in(SRC_HIGHLIGHT, md=True):
            put(f, DST_REFS, "note")
        for f in self.files_in(SRC_INSIGHT, md=True):
            put(f, DST_INBOX, "note", drop=self.skip_insights)
        for f in self.files_in(SRC_TEXTELEM, md=True):
            # kept only when another note links to it (canvas inlines the rest)
            keep = f.rel in self.link_targets
            put(f, DST_INBOX, "note", drop=not keep)
            if keep:
                self.report.detail("text elements: kept as note (link target)", f.rel)
        for f in self.asset_files():
            put(f, DST_ATTACH, "attach")

        # canvases: named from the JSON whiteboard name (source of truth)
        if self.db:
            for wb_id, wb in sorted(self.db.whiteboards.items()):
                name = self.alloc.alloc("attach", sanitize_stem(wb.get("name") or "Whiteboard"),
                                        ".canvas", f"whiteboard {wb_id}")
                self.canvas_path[wb_id] = f"{DST_CANVAS}/{name}"
                # map the exported whiteboard .md (if any) to the canvas so
                # links *to* the whiteboard keep working
                mdfile = self.wb_mdfile.get(wb_id)
                if mdfile is not None:
                    self.rename[mdfile.rel] = self.canvas_path[wb_id]
        # whiteboard .md files with no JSON record (shouldn't happen in a real
        # backup) still become canvases via a fallback grid layout
        self.fallback_wb: list[ExportFile] = []
        for f in self.files_in(SRC_WHITEBOARD, md=True):
            if f.rel in self.rename:
                continue
            if f.rel in self.dropped_trashed:
                self.rename[f.rel] = ""
                self.report.detail("skipped trashed: exported files", f.rel)
                continue
            self.fallback_wb.append(f)
        for f in self.fallback_wb:
            name = self.alloc.alloc("attach", sanitize_stem(f.stem), ".canvas", f.rel)
            self.rename[f.rel] = f"{DST_CANVAS}/{name}"

        self.rewriter = LinkRewriter(self.rename, self.report)

    # =======================================================================
    # Phase C — match JSON objects to exported files (canvas file nodes).
    # Runs BEFORE the rename map: live objects claim their files first, then
    # trashed objects claim what's left — those files are excluded from the
    # vault (the markdown export may still contain them).
    # =======================================================================
    def _match_json_objects(self) -> None:
        if not self.db:
            return
        db = self.db

        cards_m = FolderMatcher(self.files_in(SRC_CARDS, md=True))
        for cid, card in sorted(db.cards.items()):
            hit = cards_m.match(card.get("title") or "")
            if hit is not None:
                self.obj_file[cid] = hit
            else:
                self.report.detail("match: card title not found in Card Library",
                                   f"{cid[:13]}… {card.get('title')!r}")
        for card in sorted(db.trashed_rows.get("cardList", []), key=lambda r: r.get("id") or ""):
            hit = cards_m.match(card.get("title") or "")
            if hit is not None:
                self.dropped_trashed.add(hit.rel)

        pdf_files = [f for f in self.asset_files()
                     if f.folder == SRC_CARDS and f.ext.lower() == ".pdf"]
        pdfs_m = FolderMatcher(pdf_files)

        def match_pdf(pdf: dict) -> ExportFile | None:
            hit = pdfs_m.match(pdf.get("title") or "")
            if hit is None:
                fobj = db.files.get(pdf.get("fileId") or "")
                if fobj:
                    hit = pdfs_m.match(os.path.splitext(fobj.get("name") or "")[0])
            return hit

        for pid, pdf in sorted(db.pdf_cards.items()):
            hit = match_pdf(pdf)
            if hit is not None:
                self.obj_file[pid] = hit
            else:
                self.report.detail("match: pdfCard not found in Card Library",
                                   f"{pid[:13]}… {pdf.get('title')!r}")
        for pdf in sorted(db.trashed_rows.get("pdfCards", []), key=lambda r: r.get("id") or ""):
            hit = match_pdf(pdf)
            if hit is not None:
                self.dropped_trashed.add(hit.rel)

        hl_m = FolderMatcher(self.files_in(SRC_HIGHLIGHT, md=True))

        def match_hl(hl: dict) -> ExportFile | None:
            src = db.pdf_cards.get(hl.get("sourceId")) or db.web_cards.get(hl.get("sourceId"))
            src_title = (src.get("title") if src else "") or ""
            snippet = pm_to_text(pm_load(hl.get("highlight"))).strip().splitlines()
            snippet = snippet[0] if snippet else ""
            return hl_m.match(f"{src_title}{ARROW_SEP}{snippet}")

        for hid, hl in sorted(db.highlights.items()):
            hit = match_hl(hl)
            if hit is not None:
                self.obj_file[hid] = hit
            # silent miss is fine: most highlights are never on a whiteboard
        for hl in sorted(db.trashed_rows.get("highlightElements", []),
                         key=lambda r: r.get("id") or ""):
            hit = match_hl(hl)
            if hit is not None:
                self.dropped_trashed.add(hit.rel)

        ins_m = FolderMatcher(self.files_in(SRC_INSIGHT, md=True))
        for iid, ins in sorted(db.insights.items()):
            text = pm_to_text(pm_load(ins.get("content"))).strip().rstrip(".")
            hit = ins_m.match(text)
            if hit is not None:
                self.obj_file[iid] = hit

        te_m = FolderMatcher(self.files_in(SRC_TEXTELEM, md=True))
        for wb_id in sorted(db.text_elements):
            for te in sorted(db.text_elements[wb_id], key=lambda r: r.get("id") or ""):
                first = pm_to_text(pm_load(te.get("content"))).strip().splitlines()
                hit = te_m.match(first[0] if first else "")
                if hit is not None:
                    self.obj_file[te["id"]] = hit

        media_m = FolderMatcher(self.asset_files())
        for fid, fobj in sorted(db.files.items()):
            stem = os.path.splitext(fobj.get("name") or "")[0]
            hit = media_m.match(stem)
            if hit is not None:
                self.obj_file[fid] = hit

        # whiteboard .md files: live boards keep theirs (rewritten to .canvas
        # in the rename map), trashed boards' files are excluded
        wb_md = FolderMatcher(self.files_in(SRC_WHITEBOARD, md=True))
        for wb_id, wb in sorted(db.whiteboards.items()):
            hit = wb_md.match(wb.get("name") or "")
            if hit is not None:
                self.wb_mdfile[wb_id] = hit
        for wb in sorted(db.trashed_rows.get("whiteBoardList", []),
                         key=lambda r: r.get("id") or ""):
            hit = wb_md.match(wb.get("name") or "")
            if hit is not None:
                self.dropped_trashed.add(hit.rel)

    def _finalize_obj_vault(self) -> None:
        for oid, f in self.obj_file.items():
            v = self.rename.get(f.rel)
            if v:
                self.obj_vault[oid] = v

    # =======================================================================
    # Phase D — notes
    # =======================================================================
    def convert_notes(self) -> None:
        assert self.rewriter is not None
        for f in self.files_in(SRC_CARDS, md=True):
            if self.rename.get(f.rel):  # "" = excluded (trashed)
                self._convert_generic(f, kind="cards")
        for f in self.files_in(SRC_JOURNAL, md=True):
            self._convert_generic(f, kind="journals")
        for f in self.files_in(SRC_HIGHLIGHT, md=True):
            if self.rename.get(f.rel):
                self._convert_highlight(f)
        for f in self.files_in(SRC_INSIGHT, md=True):
            if self.skip_insights:
                self.report.count("insights: dropped (--skip-insights)")
                continue
            self._convert_generic(f, kind="insights")
        for f in self.files_in(SRC_TEXTELEM, md=True):
            if self.rename.get(f.rel):
                self._convert_generic(f, kind="text elements (notes)")
            else:
                self.report.count("text elements: inlined into canvas only")

    def _convert_generic(self, f: ExportFile, kind: str) -> None:
        fm, body = split_frontmatter(self._read(f))
        if fm:
            fm = self._rewrite_tags(fm)
        if self.strip_title_heading and f.folder == SRC_CARDS:
            body = self._strip_leading_title(body, f.stem)
        body = self.rewriter.rewrite(body, f.rel)
        self._write_text(self.rename[f.rel], fm + body)
        self.report.count(f"notes converted: {kind}")

    def _convert_highlight(self, f: ExportFile) -> None:
        """Highlights keep their exported shape; we only add a `source:` link
        back to the PDF/web source when it can be resolved (literature-note
        ergonomics for the Zettelkasten workflow)."""
        fm, body = split_frontmatter(self._read(f))
        body = self.rewriter.rewrite(body, f.rel)
        if not fm:
            src_link = self._highlight_source_link(f.stem)
            if src_link:
                fm = f"---\nsource: \"{src_link}\"\n---\n"
        self._write_text(self.rename[f.rel], fm + body)
        self.report.count("notes converted: highlights")

    def _highlight_source_link(self, stem: str) -> str | None:
        """`source → snippet` filenames: find the source whose title matches
        the prefix before some ` → ` occurrence (titles may contain ` → `
        themselves, so try every split position, longest prefix first)."""
        if not self.db or ARROW_SEP not in stem:
            return None
        titles: dict[str, str] = {}
        for pid, pdf in sorted(self.db.pdf_cards.items()):
            v = self.obj_vault.get(pid)
            if v and pdf.get("title"):
                titles[nfc(pdf["title"])] = v
        for wid, web in sorted(self.db.web_cards.items()):
            if web.get("title") and web.get("url"):
                titles.setdefault(nfc(web["title"]), web["url"])
        parts = stem.split(ARROW_SEP)
        for i in range(len(parts) - 1, 0, -1):
            prefix = nfc(ARROW_SEP.join(parts[:i]))
            hit = titles.get(prefix)
            if hit:
                if hit.startswith(("http://", "https://")):
                    return hit
                name = posixpath.basename(hit)
                stem2, ext = posixpath.splitext(name)
                return f"[[{stem2 if ext == '.md' else name}]]"
        return None

    def _rewrite_tags(self, fm: str) -> str:
        """Normalize every frontmatter tag for Obsidian. Per tag, in order:
        (1) if the JSON shows a hierarchy, map the plain name to its nested
        `parent/child` form; (2) sanitize — Obsidian >= 1.4 splits a tag at
        the first space and rejects punctuation, so `為你自己學 Rust` would
        silently become two tags. Runs unconditionally (the space problem is
        independent of any hierarchy and of All-Data.json). Line-based on
        purpose: it must never touch other YAML (property values may hold
        arbitrary markdown, including links with spaces)."""
        nested_map = self.db.tag_nested_by_name if self.db else {}
        lines = fm.splitlines(keepends=True)
        out, in_tags, seen = [], False, set()
        for line in lines:
            if re.match(r"^tags:\s*$", line):
                in_tags, seen = True, set()
                out.append(line)
                continue
            if in_tags:
                m = re.match(r"^(\s+-\s+)(\S.*?)\s*$", line)
                if m:
                    indent, val = m.group(1), m.group(2).strip().strip("\"'")
                    mapped = nested_map.get(val, val)
                    if mapped != val:
                        self.report.count("tags: rewritten to nested form")
                    key = nfc(mapped).strip().lstrip("#").casefold()
                    if key in PROGRAMMING_TAG_MAP:
                        tag = PROGRAMMING_TAG_MAP[key]
                        if tag != mapped:
                            self.report.detail("tags: mapped via PROGRAMMING_TAG_MAP", f"{mapped} -> {tag}")
                    else:
                        tag = sanitize_tag(mapped)
                        if not tag:
                            self.report.detail("tags: dropped (empty after sanitize)", val)
                            continue
                        if _has_blocked_ascii(nfc(mapped).strip()):
                            self.report.detail(
                                "tags: WARNING — special chars stripped, NOT in PROGRAMMING_TAG_MAP",
                                f"{val!r} -> {tag!r}  (add a mapping to keep its meaning)")
                        elif tag != mapped:
                            self.report.detail("tags: sanitized (spaces removed)", f"{val} -> {tag}")
                    if tag in seen:  # mapping/sanitization can collapse distinct tags into one
                        self.report.count("tags: duplicate dropped")
                        continue
                    seen.add(tag)
                    out.append(f"{indent}{tag}\n")
                    continue
                in_tags = False
            out.append(line)
        return "".join(out)

    @staticmethod
    def _strip_leading_title(body: str, stem: str) -> str:
        """--strip-title-heading: drop the first `# Title`/`## Title` line if
        it matches the filename (ignoring markdown decoration and escaping)."""
        m = re.match(r"\s*(#{1,2})\s+(.+)\n+", body)
        if not m:
            return body
        plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(2))  # [t](u) -> t
        plain = unescape_md(plain)                                   # \[ -> [ so it can match the stem
        plain = re.sub(r"[*_`]", "", plain).strip()
        loose = LOOSE_STRIP_RE.sub("", nfc(plain)).casefold()
        stem_loose = LOOSE_STRIP_RE.sub("", nfc(stem)).casefold()
        if loose and (loose == stem_loose or loose.startswith(stem_loose) or stem_loose.startswith(loose)):
            return body[m.end():]
        return body

    # =======================================================================
    # Phase E — attachments
    # =======================================================================
    def copy_attachments(self) -> None:
        for f in self.asset_files():
            if self.rename.get(f.rel):  # "" = excluded (trashed)
                self._copy(f, self.rename[f.rel])
                self.report.count("attachments copied")

    # =======================================================================
    # Phase F — whiteboards -> .canvas
    # =======================================================================
    @staticmethod
    def _color(c) -> str | None:
        if not c or c == "white":
            return None
        if isinstance(c, str) and re.match(r"^#[0-9a-fA-F]{6}$", c):
            return c
        return CANVAS_COLOR.get(c)

    def _node(self, inst: dict, **extra) -> dict:
        node = {
            "id": inst.get("id") or "",
            "x": round(inst.get("x") or 0),
            "y": round(inst.get("y") or 0),
            "width": round(inst.get("width") or 400),
            "height": round(inst.get("height") or 200),
        }
        node.update(extra)
        c = self._color(inst.get("color"))
        if c:
            node["color"] = c
        return node

    def _file_or_text_node(self, inst: dict, obj_id: str | None, fallback_text: str,
                           miss_key: str) -> dict:
        vault_rel = self.obj_vault.get(obj_id or "")
        if vault_rel:
            return self._node(inst, type="file", file=vault_rel)
        self.report.detail(miss_key, f"instance {str(inst.get('id'))[:13]}…")
        return self._node(inst, type="text", text=fallback_text)

    def build_canvases(self) -> None:
        if self.db:
            for wb_id, wb in sorted(self.db.whiteboards.items()):
                canvas = self._build_canvas(wb_id, wb)
                self._write_text(self.canvas_path[wb_id],
                                 json.dumps(canvas, ensure_ascii=False, indent="\t"))
                self.report.count("canvases generated (from All-Data.json)")
        for f in getattr(self, "fallback_wb", []):
            canvas = self._build_fallback_canvas(f)
            self._write_text(self.rename[f.rel],
                             json.dumps(canvas, ensure_ascii=False, indent="\t"))
            self.report.detail("canvases generated (fallback grid, no JSON record)", f.rel)

    def _build_canvas(self, wb_id: str, wb: dict) -> dict:
        db = self.db
        nodes: list[dict] = []
        node_ids: set[str] = set()

        def add(node: dict) -> None:
            if node["id"] and node["id"] not in node_ids:
                node_ids.add(node["id"])
                nodes.append(node)

        # groups first => rendered behind content nodes
        for sec in sorted(db.sections.get(wb_id, []), key=lambda r: r.get("id") or ""):
            n = self._node(sec, type="group")
            if (sec.get("title") or "").strip():
                n["label"] = sec["title"].strip()
            add(n)

        for inst in sorted(db.card_instances.get(wb_id, []), key=lambda r: r.get("id") or ""):
            card = db.cards.get(inst.get("cardId") or "")
            if card is None:
                self.report.count("canvas: instances of trashed/missing objects skipped")
                continue
            fallback = pm_to_markdown(pm_load(card.get("content"))) or (card.get("title") or "")
            add(self._file_or_text_node(inst, card["id"], fallback,
                                        "canvas: card without matched file (text fallback)"))

        for inst in sorted(db.pdf_instances.get(wb_id, []), key=lambda r: r.get("id") or ""):
            pdf = db.pdf_cards.get(inst.get("pdfCardId") or "")
            if pdf is None:
                self.report.count("canvas: instances of trashed/missing objects skipped")
                continue
            add(self._file_or_text_node(inst, pdf["id"], f"[PDF] {pdf.get('title') or ''}",
                                        "canvas: pdf without matched file (text fallback)"))

        for te in sorted(db.text_elements.get(wb_id, []), key=lambda r: r.get("id") or ""):
            # obj_vault only contains targets that actually exist in the vault,
            # so non-promoted text elements fall through to inline text nodes
            vault_rel = self.obj_vault.get(te.get("id") or "")
            if vault_rel:
                add(self._node(te, type="file", file=vault_rel))
            else:
                text = pm_to_markdown(pm_load(te.get("content")))
                add(self._node(te, type="text", text=text))

        for me in sorted(db.media_elements.get(wb_id, []), key=lambda r: r.get("id") or ""):
            vault_rel = self.obj_vault.get(me.get("fileId") or "")
            if vault_rel:
                add(self._node(me, type="file", file=vault_rel))
            elif me.get("link"):
                add(self._node(me, type="link", url=me["link"]))
            else:
                self.report.detail("canvas: media file not found (text placeholder)",
                                   f"instance {str(me.get('id'))[:13]}…")
                add(self._node(me, type="text", text=f"[{me.get('type') or 'media'}]"))

        for mi in sorted(db.media_card_instances.get(wb_id, []), key=lambda r: r.get("id") or ""):
            mc = db.media_cards.get(mi.get("mediaCardId") or "") or {}
            vault_rel = self.obj_vault.get(mc.get("fileId") or "")
            if vault_rel:
                add(self._node(mi, type="file", file=vault_rel))
            elif mc.get("url") or mc.get("link"):
                add(self._node(mi, type="link", url=mc.get("url") or mc.get("link")))
            else:
                add(self._node(mi, type="text", text=f"[media] {mc.get('title') or ''}"))

        for hi in sorted(db.highlight_instances.get(wb_id, []), key=lambda r: r.get("id") or ""):
            hl = db.highlights.get(hi.get("highlightElementId") or "")
            if hl is None:
                self.report.count("canvas: instances of trashed/missing objects skipped")
                continue
            text = pm_to_text(pm_load(hl.get("highlight"))).strip()
            add(self._file_or_text_node(hi, hl["id"], f"> {text}",
                                        "canvas: highlight without matched file (text fallback)"))

        for ii in sorted(db.insight_instances.get(wb_id, []), key=lambda r: r.get("id") or ""):
            ins = db.insights.get(ii.get("insightId") or "")
            text = pm_to_text(pm_load(ins.get("content"))).strip() if ins else ""
            add(self._file_or_text_node(ii, (ins or {}).get("id"), text,
                                        "canvas: insight without matched file (text fallback)"))

        for wi in sorted(db.web_instances.get(wb_id, []), key=lambda r: r.get("id") or ""):
            web = db.web_cards.get(wi.get("webCardId") or "")
            if web and web.get("url"):
                add(self._node(wi, type="link", url=web["url"]))
            else:
                add(self._node(wi, type="text", text=f"[web] {(web or {}).get('title') or ''}"))

        for ji in sorted(db.journal_instances.get(wb_id, []), key=lambda r: r.get("id") or ""):
            date = ji.get("date") or ji.get("journalId") or ""
            rel = f"{SRC_JOURNAL}/{date}.md"
            vault_rel = self.rename.get(nfc(rel))
            if vault_rel:
                add(self._node(ji, type="file", file=vault_rel))
            else:
                add(self._node(ji, type="text", text=f"[journal] {date}"))

        # nested whiteboards placed on this board
        for wbi in sorted(db.wb_instances_by_container.get(wb_id, []), key=lambda r: r.get("id") or ""):
            child = wbi.get("whiteboardId") or ""
            if child in self.canvas_path:
                add(self._node(wbi, type="file", file=self.canvas_path[child]))
            else:
                self.report.detail("canvas: nested whiteboard not found (text placeholder)",
                                   f"instance {str(wbi.get('id'))[:13]}…")
                add(self._node(wbi, type="text", text="[whiteboard]"))

        edges: list[dict] = []
        for con in sorted(db.connections.get(wb_id, []), key=lambda r: r.get("id") or ""):
            if con.get("beginId") not in node_ids or con.get("endId") not in node_ids:
                self.report.count("canvas: edges dropped (endpoint missing)")
                continue
            edge = {"id": con.get("id") or "", "fromNode": con["beginId"], "toNode": con["endId"]}
            if con.get("beginPos") in ("top", "right", "bottom", "left"):
                edge["fromSide"] = con["beginPos"]
            if con.get("endPos") in ("top", "right", "bottom", "left"):
                edge["toSide"] = con["endPos"]
            if con.get("beginStyle") == "arrow":
                edge["fromEnd"] = "arrow"
            if con.get("endStyle") == "none":
                edge["toEnd"] = "none"
            c = self._color(con.get("color"))
            if c:
                edge["color"] = c
            label = pm_to_text(pm_load(con.get("description"))).strip()
            if label:
                edge["label"] = label
            if con.get("controlPoints"):
                self.report.count("canvas: connection controlPoints dropped")
            edges.append(edge)

        return {"nodes": nodes, "edges": edges}

    def _build_fallback_canvas(self, f: ExportFile) -> dict:
        """A whiteboard .md without a JSON record: no geometry exists, so lay
        its listed objects out on a simple grid instead of losing them."""
        _, body = split_frontmatter(self._read(f))
        nodes, seen = [], set()
        i = 0
        for target in iter_link_targets(body, f.rel):
            vault_rel = self.rename.get(target)
            if not vault_rel or vault_rel in seen:
                continue
            seen.add(vault_rel)
            nodes.append({
                "id": f"grid-{i:04d}", "type": "file", "file": vault_rel,
                "x": (i % 4) * 460, "y": (i // 4) * 420, "width": 400, "height": 360,
            })
            i += 1
        return {"nodes": nodes, "edges": []}

    # =======================================================================
    def run(self) -> None:
        if self.export_root:
            self.scan_links()
        self._match_json_objects()   # live objects claim files, trashed ones mark drops
        self.build_rename_map()
        self._finalize_obj_vault()
        if self.export_root:
            self.convert_notes()
            self.copy_attachments()
        self.build_canvases()


# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="hepta2obsidian",
        description="Convert a Heptabase 'Export all data' backup into an Obsidian vault.")
    ap.add_argument("backup_dir", help="backup folder containing markdown-export/ and All-Data.json")
    ap.add_argument("-o", "--output", default=None,
                    help="output vault folder (default: <backup_dir>-vault next to the backup)")
    ap.add_argument("--dry-run", action="store_true",
                    help="run the full pipeline and print the report, but write nothing")
    ap.add_argument("--verbose", action="store_true", help="print full detail lists in the report")
    ap.add_argument("--strip-title-heading", action="store_true",
                    help="remove a card's leading '# Title' line when it matches the filename")
    ap.add_argument("--skip-insights", action="store_true",
                    help="do not convert AI-generated insights (links to them are unlinked)")
    args = ap.parse_args(argv)

    backup = os.path.abspath(args.backup_dir)
    if not os.path.isdir(backup):
        print(f"error: backup dir not found: {backup}", file=sys.stderr)
        return 2
    out = os.path.abspath(args.output) if args.output else backup.rstrip("/\\") + "-vault"
    if os.path.abspath(out) == backup:
        print("error: output folder must differ from the backup folder", file=sys.stderr)
        return 2

    report = Report()
    conv = Converter(backup, out, dry_run=args.dry_run,
                     strip_title_heading=args.strip_title_heading,
                     skip_insights=args.skip_insights, report=report)
    conv.run()

    mode = "DRY-RUN (nothing written)" if args.dry_run else f"vault written to: {out}"
    print(f"hepta2obsidian: {mode}")
    report.print(args.verbose)
    return 0


if __name__ == "__main__":
    sys.exit(main())
