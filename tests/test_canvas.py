import unittest
from h2o.canvas import color_to_canvas, to_side, to_end, build_edge


class TestCanvasHelpers(unittest.TestCase):
    def test_color_map(self):
        self.assertIsNone(color_to_canvas("white"))
        self.assertEqual(color_to_canvas("red"), "1")
        self.assertEqual(color_to_canvas("purple"), "6")
        self.assertIsNone(color_to_canvas("black"))

    def test_side_auto_omitted(self):
        self.assertIsNone(to_side("auto"))
        self.assertEqual(to_side("right"), "right")

    def test_end_style(self):
        self.assertEqual(to_end("none"), "none")
        self.assertEqual(to_end("default"), "arrow")
        self.assertEqual(to_end("lineArrow"), "arrow")

    def test_build_edge_omits_defaults(self):
        e = build_edge("E", "A", "B", begin_pos="right", end_pos="left",
                       begin_style="none", end_style="default",
                       color="purple", label="關聯")
        self.assertEqual(e["fromNode"], "A")
        self.assertEqual(e["fromSide"], "right")
        self.assertEqual(e["toSide"], "left")
        self.assertNotIn("toEnd", e)
        self.assertNotIn("fromEnd", e)
        self.assertEqual(e["label"], "關聯")
        self.assertEqual(e["color"], "6")

    def test_build_edge_explicit_nondefault(self):
        e = build_edge("E", "A", "B", begin_pos="auto", end_pos="auto",
                       begin_style="lineArrow", end_style="none",
                       color="white", label="")
        self.assertNotIn("fromSide", e)
        self.assertNotIn("toSide", e)
        self.assertEqual(e["fromEnd"], "arrow")
        self.assertEqual(e["toEnd"], "none")
        self.assertNotIn("color", e)
        self.assertNotIn("label", e)


from h2o.canvas import build_canvas


class _Node:
    def __init__(self, mapping): self.m = mapping
    def __call__(self, kind, oid): return self.m.get(oid)


class TestBuildCanvas(unittest.TestCase):
    def test_nodes_edges_groups(self):
        wb = {"id": "WB"}
        instances = {
            "cardInstances": [
                {"id": "I1", "whiteboardId": "WB", "cardId": "C1",
                 "x": 0, "y": 0, "width": 400, "height": 300, "color": "white"}],
            "textElements": [
                {"id": "T1", "whiteboardId": "WB", "content": None,
                 "x": 0, "y": 500, "width": 300, "height": 80, "color": "white"}],
        }
        sections = [{"id": "S1", "whiteboardId": "WB", "title": "G",
                     "x": -50, "y": -50, "width": 900, "height": 700, "color": "green"}]
        connections = []
        resolve = _Node({"I1": "Notes/Card.md"})
        cv = build_canvas(wb, instances, sections, connections,
                          resolve_file=resolve, promoted=set(),
                          render_text=lambda c: "floating")
        types = [n["type"] for n in cv["nodes"]]
        self.assertEqual(types[0], "group")
        files = [n for n in cv["nodes"] if n["type"] == "file"]
        self.assertEqual(files[0]["file"], "Notes/Card.md")
        texts = [n for n in cv["nodes"] if n["type"] == "text"]
        self.assertEqual(texts[0]["text"], "floating")
        self.assertEqual(cv["edges"], [])


    def test_webcard_and_highlight_instances(self):
        wb = {"id": "WB"}
        instances = {
            "webCardInstances": [
                {"id": "W1", "whiteboardId": "WB", "url": "https://e.com/p",
                 "x": 0, "y": 0, "width": 300, "height": 200, "color": "white"},
                {"id": "W2", "whiteboardId": "WB", "url": None,
                 "x": 0, "y": 300, "width": 300, "height": 200, "color": "white"}],
            "highlightElementInstances": [
                {"id": "H1", "whiteboardId": "WB", "content": None,
                 "x": 400, "y": 0, "width": 300, "height": 200, "color": "white"}],
        }
        cv = build_canvas(wb, instances, [], [], resolve_file=lambda k, i: None,
                          promoted=set(), render_text=lambda c: "hl-text")
        links = [n for n in cv["nodes"] if n["type"] == "link"]
        self.assertEqual(links[0]["url"], "https://e.com/p")     # webcard with url
        texts = [n for n in cv["nodes"] if n["type"] == "text"]
        self.assertIn("[web]", [t["text"] for t in texts])        # webcard w/o url
        self.assertIn("hl-text", [t["text"] for t in texts])      # highlight -> text fallback


if __name__ == "__main__":
    unittest.main()
