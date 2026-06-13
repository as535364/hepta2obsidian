import unittest
from h2o.names import nfc, byte_truncate, sanitize_filename
from h2o.names import RenameMap, resolve_link_target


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


class TestRenameMap(unittest.TestCase):
    def test_collision_dedupe_deterministic(self):
        rm = RenameMap()
        rm.register("md", "k1", "同名卡片")
        rm.register("md", "k2", "同名卡片")
        rm.register("md", "k3", "同名卡片")
        self.assertEqual(rm.name("k1"), "同名卡片")
        self.assertEqual(rm.name("k2"), "同名卡片 1")
        self.assertEqual(rm.name("k3"), "同名卡片 2")

    def test_namespaces_independent(self):
        rm = RenameMap()
        rm.register("md", "n1", "img")
        rm.register("attach", "a1", "img")
        self.assertEqual(rm.name("n1"), "img")
        self.assertEqual(rm.name("a1"), "img")

    def test_idempotent_register(self):
        rm = RenameMap()
        rm.register("md", "k1", "x")
        rm.register("md", "k1", "x")
        self.assertEqual(rm.name("k1"), "x")

    def test_register_applies_sanitize(self):
        rm = RenameMap()
        rm.register("md", "k", "A|B [x]")
        self.assertEqual(rm.name("k"), "A B x")

    def test_collision_suffix_respects_byte_cap(self):
        rm = RenameMap()
        long = "超" * 70  # >200 bytes; sanitize caps base to 198 bytes (66 chars)
        rm.register("md", "k1", long)
        rm.register("md", "k2", long)  # collision -> suffix; must stay <= 200 bytes
        self.assertLessEqual(len(rm.name("k2").encode("utf-8")), 200)
        self.assertTrue(rm.name("k2").endswith(" 1"))


class TestResolveLinkTarget(unittest.TestCase):
    def test_urldecode_and_relative(self):
        key = resolve_link_target("Journal", "../Card%20Library/%E5%8D%A1.md")
        self.assertEqual(key, "Card Library/卡.md")

    def test_arrow_decoded(self):
        key = resolve_link_target("Journal", "../Highlight/a%20%E2%86%92%20b.md")
        self.assertEqual(key, "Highlight/a → b.md")

    def test_nfc_normalized(self):
        import unicodedata
        nfd = unicodedata.normalize("NFD", "ポ")
        from urllib.parse import quote
        key = resolve_link_target("Journal", "../Card Library/" + quote(nfd) + ".md")
        self.assertEqual(key, unicodedata.normalize("NFC", "Card Library/ポ.md"))


if __name__ == "__main__":
    unittest.main()
