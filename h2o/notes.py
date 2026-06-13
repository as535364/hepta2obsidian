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
