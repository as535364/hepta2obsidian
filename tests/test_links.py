import unittest
from h2o.names import RenameMap
from h2o.links import rewrite_body


def make_map():
    rm = RenameMap()
    rm.register("md", "Card Library/卡.md", "卡")
    rm.register("md", "Highlight/a → b.md", "a → b")
    return rm


class TestRewriteBody(unittest.TestCase):
    def setUp(self):
        self.rm = make_map()

    def rewrite(self, text, folder="Journal"):
        return rewrite_body(text, self.rm, folder)[0]

    def test_md_link_to_wikilink(self):
        out = self.rewrite("see [卡.md](../Card%20Library/%E5%8D%A1.md) ok")
        self.assertEqual(out, "see [[卡]] ok")

    def test_embed_rewrite(self):
        out = self.rewrite("![[../Highlight/a → b.md]]")
        self.assertEqual(out, "![[a → b]]")

    def test_external_url_untouched(self):
        s = "go <https://example.com> and [x](https://example.com/p)"
        self.assertEqual(self.rewrite(s), s)

    def test_code_fence_protected(self):
        s = "```\n[卡.md](../Card%20Library/%E5%8D%A1.md)\n```"
        self.assertEqual(self.rewrite(s), s)

    def test_inline_code_protected(self):
        s = "use `[卡.md](../Card Library/卡.md)` literally"
        self.assertEqual(self.rewrite(s), s)

    def test_frontmatter_protected(self):
        s = ("---\nProblem: \"[x](../Card Library/卡.md)\"\n---\n"
             "body [卡.md](../Card%20Library/%E5%8D%A1.md)")
        out = self.rewrite(s)
        self.assertIn('Problem: "[x](../Card Library/卡.md)"', out)
        self.assertIn("body [[卡]]", out)

    def test_custom_text_becomes_alias(self):
        out = self.rewrite("[我的別名](../Card%20Library/%E5%8D%A1.md)")
        self.assertEqual(out, "[[卡|我的別名]]")

    def test_same_text_no_alias(self):
        out = self.rewrite("[卡](../Card%20Library/%E5%8D%A1.md)")
        self.assertEqual(out, "[[卡]]")

    def test_broken_target_degrades_to_text(self):
        out = self.rewrite("[gone.md](../Card%20Library/gone.md)")
        self.assertEqual(out, "gone.md")

    def test_escaped_bracket_title_suppresses_alias(self):
        from urllib.parse import quote
        rm = RenameMap()
        title = "[為你自己學 Rust] 切片"
        rm.register("md", "Card Library/" + title + ".md", title)  # stem -> "為你自己學 Rust 切片"
        target = "../Card%20Library/" + quote(title + ".md")
        body = "[\\[為你自己學 Rust\\] 切片.md](" + target + ")"
        out = rewrite_body(body, rm, "Journal")[0]
        self.assertEqual(out, "[[為你自己學 Rust 切片]]")


if __name__ == "__main__":
    unittest.main()
