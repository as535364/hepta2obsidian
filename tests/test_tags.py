import unittest
from h2o.tags import sanitize_tag, process_tags, ALIAS


class TestSanitizeTag(unittest.TestCase):
    def test_alias_map(self):
        self.assertEqual(sanitize_tag("C++"), ("cpp", "map"))
        self.assertEqual(sanitize_tag("c#"), ("csharp", "map"))
        self.assertEqual(sanitize_tag(".NET"), ("dotnet", "map"))
        self.assertEqual(sanitize_tag("Node.js"), ("nodejs", "map"))
        self.assertEqual(sanitize_tag("Objective-C++"), ("objcpp", "map"))
        self.assertEqual(sanitize_tag("C++17"), ("cpp17", "map"))

    def test_space_to_dash(self):
        self.assertEqual(sanitize_tag("為你自己學 Rust"), ("為你自己學-Rust", "dashed"))
        self.assertEqual(sanitize_tag("System Design"), ("System-Design", "dashed"))
        self.assertEqual(sanitize_tag("公平交易法 - 簡報"), ("公平交易法-簡報", "dashed"))
        self.assertEqual(sanitize_tag("碩論實驗 -  Superseded"),
                         ("碩論實驗-Superseded", "dashed"))

    def test_nested_slash_per_segment(self):
        self.assertEqual(sanitize_tag("深度學習 / NLP"), ("深度學習/NLP", "dashed"))
        self.assertEqual(sanitize_tag("前端/React"), ("前端/React", "clean"))

    def test_strip_lossy_warns(self):
        self.assertEqual(sanitize_tag("資料 & 演算法"), ("資料-演算法", "strip"))
        self.assertEqual(sanitize_tag("R&D"), ("RD", "strip"))
        self.assertEqual(sanitize_tag("100%純"), ("100純", "strip"))

    def test_leading_hash_not_transliterated(self):
        self.assertEqual(sanitize_tag("#hashtag"), ("hashtag", "strip"))

    def test_clean_unicode_kept(self):
        self.assertEqual(sanitize_tag("機器學習"), ("機器學習", "clean"))
        self.assertEqual(sanitize_tag("Rust🦀"), ("Rust🦀", "clean"))

    def test_empty_after_sanitize(self):
        self.assertEqual(sanitize_tag("&&&"), ("", "empty"))


class TestProcessTags(unittest.TestCase):
    def test_dedupe_and_records(self):
        out, records, warnings = process_tags(["C++", "C++", "資料 & 演算法", "&&&"])
        self.assertEqual(out, ["cpp", "資料-演算法"])
        self.assertIn(("C++", "cpp", "map"), records)
        self.assertIn(("資料 & 演算法", "資料-演算法", "strip"), records)
        self.assertIn(("&&&", "", "empty"), records)
        self.assertEqual(sorted(warnings), sorted(["資料 & 演算法", "&&&"]))

    def test_seed_has_known_languages(self):
        self.assertEqual(ALIAS["c++"], "cpp")
        self.assertEqual(ALIAS["c#"], "csharp")
        self.assertEqual(ALIAS["f#"], "fsharp")


if __name__ == "__main__":
    unittest.main()
