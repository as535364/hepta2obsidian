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


if __name__ == "__main__":
    unittest.main()
