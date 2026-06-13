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
        base = "a" * 250  # sanitize caps to exactly 200 bytes
        rm.register("md", "k1", base)
        rm.register("md", "k2", base)  # old code: 200 + ' 1' = 202 bytes; must stay <= 200
        self.assertEqual(len(rm.name("k1").encode("utf-8")), 200)
        self.assertLessEqual(len(rm.name("k2").encode("utf-8")), 200)
        self.assertTrue(rm.name("k2").endswith(" 1"))
        # two-digit suffix (' 11' = 3 bytes) must also stay within the cap
        for i in range(3, 13):
            rm.register("md", f"k{i}", base)
        self.assertTrue(rm.name("k12").endswith(" 11"))
        self.assertLessEqual(len(rm.name("k12").encode("utf-8")), 200)


    def test_register_with_extension_dedupes_stem(self):
        rm = RenameMap()
        rm.register("attach", "Whiteboard/a-assets/img.png", "img", ext=".png")
        rm.register("attach", "Card Library/b-assets/img.png", "img", ext=".png")
        self.assertEqual(rm.name("Whiteboard/a-assets/img.png"), "img.png")
        self.assertEqual(rm.name("Card Library/b-assets/img.png"), "img 1.png")

    def test_register_default_no_extension(self):
        rm = RenameMap()
        rm.register("md", "k", "卡")
        self.assertEqual(rm.name("k"), "卡")  # unchanged behavior, ext defaults to ""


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
