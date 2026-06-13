"""Rewrite markdown-body links/embeds to Obsidian wikilinks (SPEC §6).
Order: protect (frontmatter/code) -> embed pass -> md-link pass.
Embeds ![[..]] are handled before [..](..) so generated [[..]] is never re-scanned."""
import re
from .names import resolve_link_target, sanitize_filename

_EMBED = re.compile(r"!\[\[([^\]]+?)\]\]")
_MDLINK = re.compile(r"(?<!\!)\[((?:[^\[\]]|\\\[|\\\])*)\]\(([^)]+)\)")
_EXTERNAL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)


def _unescape(s):
    return s.replace("\\[", "[").replace("\\]", "]")


def _alias_part(target_stem, text):
    """Return '' if text only differs from target by sanitization, else '|alias'."""
    clean = _unescape(text).strip()
    base = clean[:-3] if clean.endswith(".md") else clean
    if clean == target_stem or base == target_stem or sanitize_filename(base) == target_stem:
        return ""
    safe = clean.replace("|", "/").replace("[", "(").replace("]", ")")
    safe = safe.replace("#", " ").replace("^", " ")
    return "|" + safe


def _resolve(rm, folder, raw_target, counters):
    if _EXTERNAL.match(raw_target):
        return None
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
    parts = re.split(r"(```.*?```)", rest, flags=re.S)
    for p in parts:
        chunks.append((p.startswith("```"), p))
    return chunks


def _rewrite_segment(seg, rm, folder, counters):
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
        return _unescape(text)
    counters["link"] += 1
    return f"[[{name}{_alias_part(name, text)}]]"


def rewrite_body(text, rename_map, folder):
    counters = {"link": 0, "embed": 0, "broken": 0}
    out = []
    for protected, chunk in _split_protected(text):
        out.append(chunk if protected
                   else _rewrite_segment(chunk, rename_map, folder, counters))
    return "".join(out), counters
