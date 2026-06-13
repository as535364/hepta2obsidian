"""Copy all binary attachments into Attachments/ (SPEC §10)."""
import os
import shutil
import unicodedata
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
                    continue
                found.append(os.path.join(dirpath, fn))
    return sorted(found)


def attach_key(src, md_root):
    """Relative-to-md_root NFC posix key, matching what link resolution produces."""
    rel = os.path.relpath(src, md_root).replace(os.sep, "/")
    return unicodedata.normalize("NFC", rel)


def register_attachments(binaries, md_root, rename_map):
    """Register every binary in the 'attach' namespace under its relative key,
    keeping the extension. Deterministic (sorted by src)."""
    for src in sorted(binaries):
        base = os.path.basename(src)
        stem, ext = os.path.splitext(base)
        rename_map.register("attach", attach_key(src, md_root), stem, ext=ext)


def copy_attachments(binaries, md_root, rename_map, out_dir, dry_run=False):
    """Copy each binary into Attachments/<registered name>. Returns count."""
    dest_root = os.path.join(out_dir, "Attachments")
    n = 0
    for src in sorted(binaries):
        new = rename_map.name(attach_key(src, md_root))
        if new is None:
            continue
        if not dry_run:
            os.makedirs(dest_root, exist_ok=True)
            shutil.copy2(src, os.path.join(dest_root, new))
        n += 1
    return n
