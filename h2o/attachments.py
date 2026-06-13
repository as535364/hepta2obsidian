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
                    continue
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
