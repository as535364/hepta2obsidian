import unittest
from h2o.report import Report


class TestReport(unittest.TestCase):
    def test_counts_and_full_warning_list(self):
        r = Report()
        r.bump("notes", 3)
        r.add_tag_records([("資料 & 演算法", "資料-演算法", "strip"),
                           ("C++", "cpp", "map")])
        r.warn_tags(["資料 & 演算法"])
        text = r.render()
        self.assertIn("notes: 3", text)
        self.assertIn("資料 & 演算法 -> 資料-演算法", text)
        self.assertIn("WARNING", text)
        self.assertIn("資料 & 演算法", text)

    def test_warnings_never_truncated(self):
        r = Report()
        r.warn_tags([f"t{i}&" for i in range(100)])
        text = r.render()
        self.assertIn("t99&", text)


    def test_dedupes_records_and_warnings_with_counts(self):
        r = Report()
        r.add_tag_records([("System Design", "System-Design", "dashed")] * 3
                          + [("C++", "cpp", "map")])
        r.warn_tags(["資料 & 演算法", "資料 & 演算法"])
        text = r.render()
        # one line per unique transform, with a (×N) when repeated
        self.assertEqual(text.count("System Design -> System-Design"), 1)
        self.assertIn("(×3)", text)
        self.assertEqual(text.count("C++ -> cpp"), 1)
        # warning deduped too
        self.assertEqual(text.count("資料 & 演算法"), 1)


if __name__ == "__main__":
    unittest.main()
