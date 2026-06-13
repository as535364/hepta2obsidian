"""Filename sanitization and the global rename map (SPEC §5)."""
import re
import unicodedata

_ILLEGAL = set('\\/:*?"<>|#^[]')
_MAX_BYTES = 200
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
