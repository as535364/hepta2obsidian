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


def _geo(inst):
    return {"x": round(inst.get("x", 0)), "y": round(inst.get("y", 0)),
            "width": round(inst.get("width", 0)), "height": round(inst.get("height", 0))}


def _node(nid, ntype, inst, **extra):
    n = {"id": nid, "type": ntype, **_geo(inst)}
    c = color_to_canvas(inst.get("color"))
    if c:
        n["color"] = c
    n.update(extra)
    return n


def build_canvas(wb, instances, sections, connections, resolve_file,
                 promoted, render_text):
    """Build a JSONCanvas dict for whiteboard `wb`.
    - resolve_file(kind, instance_id) -> vault path or None
    - promoted: set of text-element ids that became Inbox notes (use file node)
    - render_text(content) -> markdown string for inline text/fallback nodes
    Groups are emitted first (underneath). Edges to missing nodes are dropped."""
    nodes, node_ids = [], set()

    for sec in sections:
        n = _node(sec["id"], "group", sec, label=sec.get("title", ""))
        nodes.append(n); node_ids.add(sec["id"])

    def add(inst, ntype, **extra):
        nodes.append(_node(inst["id"], ntype, inst, **extra))
        node_ids.add(inst["id"])

    for inst in instances.get("cardInstances", []):
        path = resolve_file("card", inst["id"])
        if path:
            add(inst, "file", file=path)
        else:
            add(inst, "text", text=render_text(inst.get("content")))
    for inst in instances.get("pdfCardInstances", []):
        path = resolve_file("pdf", inst["id"])
        if path:
            add(inst, "file", file=path)
        else:
            add(inst, "text", text="[PDF]")
    for inst in instances.get("textElements", []):
        if inst["id"] in promoted:
            path = resolve_file("text", inst["id"])
            if path:
                add(inst, "file", file=path)
            else:
                add(inst, "text", text=render_text(inst.get("content")))
        else:
            add(inst, "text", text=render_text(inst.get("content")))
    for inst in instances.get("mediaElements", []):
        path = resolve_file("media", inst["id"])
        if path:
            add(inst, "file", file=path)
        elif inst.get("link"):
            add(inst, "link", url=inst["link"])
        else:
            add(inst, "text", text="[media]")
    for inst in instances.get("webCardInstances", []):
        url = inst.get("url")
        if url:
            add(inst, "link", url=url)
        else:
            add(inst, "text", text="[web]")
    for inst in instances.get("highlightElementInstances", []):
        path = resolve_file("highlight", inst["id"])
        if path:
            add(inst, "file", file=path)
        else:
            add(inst, "text", text=render_text(inst.get("content")))
    for inst in instances.get("whiteboardInstances", []):
        path = resolve_file("whiteboard", inst["id"])
        if path:
            add(inst, "file", file=path)

    edges = []
    for con in connections:
        if con["beginId"] not in node_ids or con["endId"] not in node_ids:
            continue
        edges.append(build_edge(
            con["id"], con["beginId"], con["endId"],
            con.get("beginPos"), con.get("endPos"),
            con.get("beginStyle"), con.get("endStyle"),
            con.get("color"), render_text(con.get("description")).strip()))
    return {"nodes": nodes, "edges": edges}
