#!/usr/bin/env python3
"""Heptabase backup -> Obsidian vault. CLI entry + pipeline orchestration (SPEC §2,§11).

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
from h2o.notes import convert_folder
from h2o.attachments import find_binaries, register_attachments, copy_attachments
from h2o.canvasbuild import build_canvases
from h2o.matching import match_titles_to_files

# source md folder -> vault destination folder
FOLDER_OF_TYPE = [
    ("Card Library", "Notes"), ("Journal", "Journal"), ("Highlight", "References"),
    ("Insight", "Inbox"), ("Text Element", "Inbox"),
]


def _md_files(md_root, folder):
    fdir = os.path.join(md_root, folder)
    if not os.path.isdir(fdir):
        return []
    return sorted(fn for fn in os.listdir(fdir) if fn.endswith(".md"))


def _excluded_card_files(model, md_root):
    """Card Library .md files that belong to trashed cards (live claims first,
    trashed claims leftovers) — these must NOT be emitted as notes (SPEC §7,§I)."""
    files = _md_files(md_root, "Card Library")
    live = sorted((cid, c.get("title") or "")
                  for cid, c in model.cards.items() if not c.get("isTrashed"))
    trashed = sorted((cid, c.get("title") or "")
                     for cid, c in model.cards.items() if c.get("isTrashed"))
    _, leftover = match_titles_to_files(live, files)
    trashed_claim, _ = match_titles_to_files(trashed, leftover)
    return set(trashed_claim.values())


def _note_entries(md_root, promoted, skip_insights, excluded):
    """(key, stem) for every .md that will be emitted as a note, deterministically."""
    entries = []
    for folder in MD_FOLDERS:
        if folder == "Whiteboard":
            continue
        if folder == "Insight" and skip_insights:
            continue
        for fn in _md_files(md_root, folder):
            if folder == "Card Library" and fn in excluded:
                continue
            key = nfc(f"{folder}/{fn}")
            if folder == "Text Element" and key not in promoted:
                continue
            entries.append((key, fn[:-3]))
    return entries


def run(args):
    report = Report()
    model = load_backup(args.backup_dir)
    md_root = model.md_root
    out_dir = args.out or (args.backup_dir.rstrip("/\\") + "-vault")

    # P1 scan -> which text elements are linked (promote to Inbox)
    targets = scan_link_targets(md_root)
    promoted = {nfc(f"Text Element/{fn}") for fn in _md_files(md_root, "Text Element")
                if nfc(f"Text Element/{fn}") in targets}

    # Compute Card Library files claimed by trashed cards (SPEC §7,§I)
    excluded = _excluded_card_files(model, md_root)

    # P2 global rename map: notes (md namespace) + attachments (attach namespace)
    rename_map = RenameMap()
    for key, stem in sorted(_note_entries(md_root, promoted, args.skip_insights, excluded)):
        rename_map.register("md", key, stem)
    bins = find_binaries(md_root)
    register_attachments(bins, md_root, rename_map)

    # P4 convert notes
    for folder, dest in FOLDER_OF_TYPE:
        if folder == "Insight" and args.skip_insights:
            continue
        if folder == "Text Element":
            files = [fn for fn in _md_files(md_root, folder)
                     if nfc(f"{folder}/{fn}") in promoted]
        elif folder == "Card Library":
            files = [fn for fn in _md_files(md_root, folder) if fn not in excluded]
        else:
            files = _md_files(md_root, folder)
        n = convert_folder(md_root, folder, dest, files, rename_map, out_dir,
                           report, strip_title=args.strip_title_heading,
                           dry_run=args.dry_run)
        report.bump(dest.lower(), n)

    # P5 attachments
    report.bump("attachments", copy_attachments(bins, md_root, rename_map,
                                                 out_dir, args.dry_run))

    # P6 canvas
    build_canvases(model, rename_map, out_dir, report, args.dry_run)

    print(report.render())
    if args.verbose:
        tail = " (dry-run, nothing written)" if args.dry_run else ""
        print(f"\nOutput: {out_dir}{tail}")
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
