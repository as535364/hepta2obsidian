"""Wire whiteboards into Obsidian Canvas files (SPEC §8, pipeline P6). JSON-only."""
import json
import os

from .canvas import build_canvas
from .matching import match_titles_to_files
from .names import nfc
from .prosemirror import to_markdown
from .attachments import find_binaries, attach_key


def _by_whiteboard(rows):
    d = {}
    for r in rows:
        d.setdefault(r.get("whiteboardId"), []).append(r)
    return d


def build_canvases(model, rename_map, out_dir, report, dry_run=False):
    md_root = model.md_root
    live_wbs = sorted((w for w in model.list("whiteBoardList") if not w.get("isTrashed")),
                      key=lambda w: w["id"])
    # canvas names live in the md namespace; vault path = Canvas/<name>.canvas
    for w in live_wbs:
        rename_map.register("md", f"whiteboard/{w['id']}", w.get("name") or "Untitled")
    canvas_name = {w["id"]: rename_map.name(f"whiteboard/{w['id']}") for w in live_wbs}

    # card instance -> Notes path (match live cards to Card Library .md files)
    card_dir = os.path.join(md_root, "Card Library")
    card_files = (sorted(fn for fn in os.listdir(card_dir) if fn.endswith(".md"))
                  if os.path.isdir(card_dir) else [])
    live_cards = sorted(((cid, c.get("title") or "")
                         for cid, c in model.cards.items() if not c.get("isTrashed")))
    card_claim, _ = match_titles_to_files(live_cards, card_files)

    def note_path(cid):
        fn = card_claim.get(cid)
        if not fn:
            return None
        name = rename_map.name(nfc("Card Library/" + fn))
        return f"Notes/{name}.md" if name else None

    # fileId -> Attachments path (shared by pdf + media), by unique basename
    attach_by_base = {}
    for src in find_binaries(md_root):
        attach_by_base.setdefault(os.path.basename(src), []).append(src)

    def attach_path(file_id):
        f = model.files.get(file_id)
        if not f:
            return None
        srcs = attach_by_base.get(f.get("name"))
        if not srcs or len(srcs) != 1:
            return None
        name = rename_map.name(attach_key(srcs[0], md_root))
        return f"Attachments/{name}" if name else None

    cardI = _by_whiteboard(model.list("cardInstances"))
    pdfI = _by_whiteboard(model.list("pdfCardInstances"))
    textI = _by_whiteboard(model.list("textElements"))
    mediaI = _by_whiteboard(model.list("mediaElements"))
    webI = _by_whiteboard(model.list("webCardInstances"))
    hlI = _by_whiteboard(model.list("highlightElementInstances"))
    secI = _by_whiteboard(model.list("sections"))
    conI = _by_whiteboard(model.list("connections"))
    nestedI = {}
    for inst in model.list("whiteboardInstances"):
        if inst.get("containerType") == "whiteboard":
            nestedI.setdefault(inst.get("containerId"), []).append(inst)

    n, dropped_cp = 0, 0
    for w in live_wbs:
        wid = w["id"]
        cinsts = [i for i in sorted(cardI.get(wid, []), key=lambda x: x["id"])
                  if not model.is_trashed("card", i.get("cardId"))]
        nested = sorted(nestedI.get(wid, []), key=lambda x: x["id"])
        webs = []
        for inst in sorted(webI.get(wid, []), key=lambda x: x["id"]):
            wc = model.web_cards.get(inst.get("cardId"))
            inst2 = dict(inst)
            inst2["url"] = wc.get("url") if wc else None
            webs.append(inst2)
        hls = []
        for inst in sorted(hlI.get(wid, []), key=lambda x: x["id"]):
            he = model.highlights.get(inst.get("highlightElementId"))
            inst2 = dict(inst)
            inst2["content"] = he.get("highlight") if he else None
            hls.append(inst2)
        instances = {
            "cardInstances": cinsts,
            "pdfCardInstances": sorted(pdfI.get(wid, []), key=lambda x: x["id"]),
            "textElements": sorted(textI.get(wid, []), key=lambda x: x["id"]),
            "mediaElements": sorted(mediaI.get(wid, []), key=lambda x: x["id"]),
            "webCardInstances": webs,
            "highlightElementInstances": hls,
            "whiteboardInstances": nested,
        }
        sections = sorted(secI.get(wid, []), key=lambda x: x["id"])
        connections = sorted(conI.get(wid, []), key=lambda x: x["id"])
        dropped_cp += sum(1 for c in connections if c.get("controlPoints"))

        ic = {i["id"]: i.get("cardId") for i in cinsts}
        ip = {i["id"]: i.get("pdfCardId") for i in instances["pdfCardInstances"]}
        im = {i["id"]: i.get("fileId") for i in instances["mediaElements"]}
        iw = {i["id"]: i.get("whiteboardId") for i in nested}

        def resolve_file(kind, iid, _ic=ic, _ip=ip, _im=im, _iw=iw):
            if kind == "card":
                return note_path(_ic.get(iid))
            if kind == "pdf":
                pdf = model.pdf_cards.get(_ip.get(iid))
                return attach_path(pdf.get("fileId")) if pdf else None
            if kind == "media":
                return attach_path(_im.get(iid))
            if kind == "whiteboard":
                cb = _iw.get(iid)
                if cb and not model.is_trashed("whiteboard", cb) and cb in canvas_name:
                    return f"Canvas/{canvas_name[cb]}.canvas"
                return None
            return None

        cv = build_canvas(w, instances, sections, connections,
                          resolve_file=resolve_file, promoted=set(),
                          render_text=lambda c: to_markdown(c))
        if not dry_run:
            cdir = os.path.join(out_dir, "Canvas")
            os.makedirs(cdir, exist_ok=True)
            with open(os.path.join(cdir, canvas_name[wid] + ".canvas"),
                      "w", encoding="utf-8", newline="") as fh:
                fh.write(json.dumps(cv, ensure_ascii=False, indent="\t"))
        n += 1
    report.bump("canvas", n)
    if dropped_cp:
        report.bump("canvas_controlpoints_dropped", dropped_cp)
