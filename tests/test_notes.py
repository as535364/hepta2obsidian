import unittest
from h2o.notes import split_frontmatter, rewrite_frontmatter_tags, strip_title_heading


class TestFrontmatter(unittest.TestCase):
    def test_split(self):
        fm, body = split_frontmatter("---\ntags:\n  - a\n---\n# T\n\nbody\n")
        self.assertEqual(fm, "tags:\n  - a")
        self.assertEqual(body, "# T\n\nbody\n")

    def test_no_frontmatter(self):
        fm, body = split_frontmatter("# T\n\nbody")
        self.assertIsNone(fm)
        self.assertEqual(body, "# T\n\nbody")

    def test_rewrite_tags_only(self):
        fm = ('tags:\n  - 為你自己學 Rust\n  - C++\n'
              'Problem: "**[x](https://e.com)**"')
        new_fm, records, warnings = rewrite_frontmatter_tags(fm)
        self.assertIn("  - 為你自己學-Rust", new_fm)
        self.assertIn("  - cpp", new_fm)
        self.assertIn('Problem: "**[x](https://e.com)**"', new_fm)

    def test_strip_title_heading_unescapes_for_match(self):
        body = "# \\[為你自己學 Rust\\] 切片\n\nrest\n"
        out = strip_title_heading(body, "[為你自己學 Rust] 切片")
        self.assertEqual(out, "rest\n")

    def test_strip_title_heading_keeps_when_mismatch(self):
        body = "# Other\n\nrest\n"
        self.assertEqual(strip_title_heading(body, "Title"), body)


if __name__ == "__main__":
    unittest.main()
