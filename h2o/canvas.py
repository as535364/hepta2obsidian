"""Whiteboard -> Obsidian Canvas (.canvas JSON) — JSON-only source (SPEC §8)."""

_COLOR = {"red": "1", "orange": "2", "yellow": "3",
          "green": "4", "blue": "5", "purple": "6"}
_SIDES = {"top", "right", "bottom", "left"}


def color_to_canvas(name):
    """Heptabase color name -> Obsidian preset '1'..'6', or None (omit)."""
    return _COLOR.get(name)


def to_side(pos):
    return pos if pos in _SIDES else None


def to_end(style):
    return "none" if style == "none" else "arrow"


def build_edge(eid, from_node, to_node, begin_pos, end_pos,
               begin_style, end_style, color, label):
    """Build a JSONCanvas edge, omitting values equal to Obsidian defaults
    (toEnd default=arrow, fromEnd default=none)."""
    e = {"id": eid, "fromNode": from_node, "toNode": to_node}
    fs, ts = to_side(begin_pos), to_side(end_pos)
    if fs:
        e["fromSide"] = fs
    if ts:
        e["toSide"] = ts
    fe, te = to_end(begin_style), to_end(end_style)
    if fe != "none":
        e["fromEnd"] = fe
    if te != "arrow":
        e["toEnd"] = te
    c = color_to_canvas(color)
    if c:
        e["color"] = c
    if label:
        e["label"] = label
    return e
