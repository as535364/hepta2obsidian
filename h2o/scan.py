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
