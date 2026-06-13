import unittest
from h2o.names import nfc, byte_truncate, sanitize_filename


class TestSanitizeFilename(unittest.TestCase):
    def test_illegal_ascii_becomes_space(self):
        self.assertEqual(sanitize_filename("A|B #tag [x]"), "A B tag x")
        self.assertEqual(sanitize_filename("foo/bar: baz?"), "foo bar baz")

    def test_fullwidth_and_arrow_kept(self):
        self.assertEqual(sanitize_filename("動態規劃：從零到一？"), "動態規劃：從零到一？")
        self.assertEqual(sanitize_filename("來源 → 重點"), "來源 → 重點")

    def test_escaped_brackets_real_title(self):
        self.assertEqual(sanitize_filename("[為你自己學 Rust] 函數"),
                         "為你自己學 Rust 函數")

    def test_trim_and_collapse(self):
        self.assertEqual(sanitize_filename("  a   b .. "), "a b")

    def test_degenerate(self):
        self.assertEqual(sanitize_filename("?"), "Untitled")
        self.assertEqual(sanitize_filename(""), "Untitled")
        self.assertEqual(sanitize_filename("：："), "：：")

    def test_byte_truncate_keeps_char_boundary(self):
        s = "超" * 100
        out = byte_truncate(s, 200)
        self.assertLessEqual(len(out.encode("utf-8")), 200)
        self.assertEqual(out, "超" * 66)

    def test_sanitize_caps_bytes(self):
        out = sanitize_filename("超" * 100)
        self.assertLessEqual(len(out.encode("utf-8")), 200)

    def test_nfc(self):
        import unicodedata
        nfd = unicodedata.normalize("NFD", "ポインタ")
        self.assertEqual(nfc(nfd), "ポインタ")
        self.assertNotEqual(nfd, "ポインタ")


if __name__ == "__main__":
    unittest.main()
