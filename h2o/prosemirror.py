"""Minimal ProseMirror -> Markdown / plain-text renderer (fallback only, SPEC §9).
Used ONLY when there is no markdown-export counterpart (canvas text nodes,
connection labels, degenerate fallbacks)."""
import json


def _load(content):
    if isinstance(content, str):
        try:
            return json.loads(content)
        except (ValueError, TypeError):
            return {"type": "doc", "content": []}
    return content or {"type": "doc", "content": []}


def _inline(nodes):
    out = []
    for n in nodes or []:
        t = n.get("type")
        if t == "text":
            s = n.get("text", "")
            for m in n.get("marks", []):
                mt = m.get("type")
                if mt == "strong":
                    s = f"**{s}**"
                elif mt == "code":
                    s = f"`{s}`"
                elif mt == "link":
                    href = (m.get("attrs") or {}).get("href", "")
                    s = f"[{s}]({href})"
            out.append(s)
        elif t == "hard_break":
            out.append("\n")
        elif t == "image":
            src = (n.get("attrs") or {}).get("src", "")
            out.append(f"![]({src})")
        else:
            out.append(_inline(n.get("content")))
    return "".join(out)


def _block(node, depth=0):
    t = node.get("type")
    pad = "    " * depth
    if t in ("doc",):
        return _blocks(node.get("content"), depth)
    if t == "heading":
        lvl = (node.get("attrs") or {}).get("level", 1)
        return "#" * lvl + " " + _inline(node.get("content"))
    if t == "paragraph":
        return _inline(node.get("content"))
    if t == "bullet_list_item":
        return pad + "- " + _inline(node.get("content")) + _children(node, depth)
    if t == "numbered_list_item":
        return pad + "1. " + _inline(node.get("content")) + _children(node, depth)
    if t == "todo_list_item":
        box = "x" if (node.get("attrs") or {}).get("checked") else " "
        return pad + f"- [{box}] " + _inline(node.get("content")) + _children(node, depth)
    if t == "code_block":
        return "```\n" + _inline(node.get("content")) + "\n```"
    if t == "blockquote":
        inner = _blocks(node.get("content"), depth)
        return "\n".join("> " + ln for ln in inner.split("\n"))
    return _inline(node.get("content"))


def _children(node, depth):
    kids = node.get("children")
    if not kids:
        return ""
    return "\n" + _blocks(kids, depth + 1)


def _listish(x):
    s = x.lstrip()
    return s.startswith(("- ", "1. ", "- ["))


def _blocks(nodes, depth=0):
    parts = [_block(n, depth) for n in (nodes or [])]
    parts = [p for p in parts if p != ""]
    out = ""
    for i, p in enumerate(parts):
        if i == 0:
            out = p
            continue
        sep = "\n" if _listish(parts[i - 1]) and _listish(p) else "\n\n"
        out += sep + p
    return out


def to_markdown(content):
    return _blocks(_load(content).get("content"))


def to_text(content):
    return _inline(_load(content).get("content")) or _flatten(_load(content))


def _flatten(node):
    if isinstance(node, dict):
        if node.get("type") == "text":
            return node.get("text", "")
        return "".join(_flatten(c) for c in node.get("content", []))
    return ""
