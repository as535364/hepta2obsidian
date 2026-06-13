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
    status = max(statuses, key=lambda s: _ORDER[s]) if statuses else "clean"
    # If result differs from raw but all segments were clean, upgrade to dashed
    # (e.g. spaces around '/' were stripped away).
    if result != raw and _ORDER[status] < _ORDER["dashed"]:
        status = "dashed"
    if result == raw and status == "clean":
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
