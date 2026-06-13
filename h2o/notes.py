"""Note conversion helpers: frontmatter tag rewriting, H1 handling (SPEC §4.7,§6)."""
import os
import re
from .tags import process_tags
from .names import nfc
from .links import rewrite_body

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


def _read(path):
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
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
