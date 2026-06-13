"""Match JSON object titles to actual exported filenames (SPEC §7).
Ordered strategies; each file claimed once; caller passes live objects first,
then call again with trashed objects to claim leftovers (for exclusion)."""
import unicodedata

_ILLEGAL = set('\\/:*?"<>|#^[]')
_MIN_TRUNC_BYTES = 100
_FULL2HALF = {"：": ":", "，": ",", "？": "?", "（": "(", "）": ")",
              "！": "!", "｜": "|", "；": ";"}


def _stem(fn):
    return fn[:-3] if fn.endswith(".md") else fn


def _nfc(s):
    return unicodedata.normalize("NFC", s)


def _loose(s):
    s = _nfc(s)
    s = "".join(_FULL2HALF.get(c, c) for c in s)
    s = "".join(c for c in s if c not in _ILLEGAL and c != "!" and not c.isspace())
    return s.casefold()


def match_titles_to_files(objects, files):
    """objects: [(obj_id, title), ...]; files: [filename.md, ...].
    Returns (claimed: {obj_id: filename}, leftovers: [unclaimed filename...]).
    Strategies in order: exact stem, collision suffix 'title N', truncation
    prefix, loose (fullwidth/illegal-stripped)."""
    available = {_nfc(_stem(f)): f for f in files}
    by_loose = {}
    for f in files:
        by_loose.setdefault(_loose(_stem(f)), []).append(f)
    taken = set()
    claimed = {}

    def take(fn):
        taken.add(fn)
        return fn

    for oid, title in objects:
        t = _nfc(title)
        if t in available and available[t] not in taken:
            claimed[oid] = take(available[t]); continue
        hit = None
        for n in range(1, 50):
            cand = available.get(f"{t} {n}")
            if cand and cand not in taken:
                hit = cand; break
        if hit:
            claimed[oid] = take(hit); continue
        pref = None
        for stem, fn in sorted(available.items()):
            if fn in taken:
                continue
            if (t.startswith(stem) and len(t) > len(stem)
                    and len(stem.encode("utf-8")) >= _MIN_TRUNC_BYTES):
                pref = fn; break
        if pref:
            claimed[oid] = take(pref); continue
        for cand in by_loose.get(_loose(t), []):
            if cand not in taken:
                claimed[oid] = take(cand); break

    leftovers = [f for f in files if f not in taken]
    return claimed, leftovers
