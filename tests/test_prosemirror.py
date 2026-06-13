import unittest
from h2o.prosemirror import to_text, to_markdown


def doc(*nodes):
    return {"type": "doc", "content": list(nodes)}


def para(*texts):
    return {"type": "paragraph", "content": list(texts)}


def text(s, marks=None):
    n = {"type": "text", "text": s}
    if marks:
        n["marks"] = marks
    return n


class TestProseMirror(unittest.TestCase):
    def test_accepts_json_string(self):
        import json
        self.assertEqual(to_text(json.dumps(doc(para(text("hi"))))), "hi")

    def test_heading_and_para(self):
        d = doc({"type": "heading", "attrs": {"level": 2},
                 "content": [text("Title")]}, para(text("body")))
        self.assertEqual(to_markdown(d), "## Title\n\nbody")

    def test_marks_strong_and_link(self):
        d = doc(para(text("a"), text("b", [{"type": "strong"}]),
                     text("c", [{"type": "link", "attrs": {"href": "http://x"}}])))
        self.assertEqual(to_markdown(d), "a**b**[c](http://x)")

    def test_flat_list_items(self):
        d = doc({"type": "bullet_list_item", "content": [text("one")]},
                {"type": "bullet_list_item", "content": [text("two")]})
        self.assertEqual(to_markdown(d), "- one\n- two")

    def test_numbered_and_todo(self):
        d = doc({"type": "numbered_list_item", "content": [text("a")]},
                {"type": "todo_list_item", "attrs": {"checked": True},
                 "content": [text("done")]})
        self.assertEqual(to_markdown(d), "1. a\n- [x] done")

    def test_nested_children_list_item(self):
        d = doc({"type": "bullet_list_item", "content": [text("parent")],
                 "children": [{"type": "bullet_list_item", "content": [text("kid")]}]})
        self.assertEqual(to_markdown(d), "- parent\n    - kid")

    def test_code_block_and_quote(self):
        d = doc({"type": "code_block", "content": [text("x=1")]},
                {"type": "blockquote", "content": [para(text("q"))]})
        self.assertEqual(to_markdown(d), "```\nx=1\n```\n\n> q")

    def test_unknown_node_falls_back_to_text(self):
        d = doc({"type": "mystery", "content": [text("salvaged")]})
        self.assertEqual(to_text(d), "salvaged")


if __name__ == "__main__":
    unittest.main()
