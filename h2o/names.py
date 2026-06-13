"""Filename sanitization and the global rename map (SPEC §5)."""
import posixpath
import re
import unicodedata
from urllib.parse import unquote

_ILLEGAL = set('\\/:*?"<>|#^[]')
_MAX_BYTES = 200  # SPEC §5: vault filename cap (UTF-8 bytes)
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
        self._name = {}
        self._taken = {}

    def register(self, namespace, key, desired, ext=""):
        if key in self._name:
            return self._name[key]
        taken = self._taken.setdefault(namespace, set())
        base = sanitize_filename(desired)
        stem = base
        i = 0
        while (stem + ext).casefold() in taken:
            i += 1
            suffix = f" {i}"
            room = _MAX_BYTES - len((suffix + ext).encode("utf-8"))
            stem = byte_truncate(base, room) + suffix
        full = stem + ext
        taken.add(full.casefold())
        self._name[key] = full
        return full

    def name(self, key):
        return self._name.get(key)

    def has(self, key):
        return key in self._name
