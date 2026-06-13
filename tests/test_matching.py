import unittest
from h2o.matching import match_titles_to_files


class TestMatching(unittest.TestCase):
    def test_exact_collision_and_loose(self):
        files = ["同名卡片.md", "同名卡片 1.md", "動態規劃：從零到一？.md"]
        live = [("c1", "同名卡片"), ("c2", "同名卡片"),
                ("c3", "動態規劃:從零到一?")]
        claimed, leftovers = match_titles_to_files(live, files)
        self.assertEqual(claimed["c1"], "同名卡片.md")
        self.assertEqual(claimed["c2"], "同名卡片 1.md")
        self.assertEqual(claimed["c3"], "動態規劃：從零到一？.md")
        self.assertEqual(leftovers, [])

    def test_live_first_then_trashed(self):
        files = ["卡.md"]
        live = [("live", "卡")]
        claimed, leftovers = match_titles_to_files(live, files)
        self.assertEqual(claimed["live"], "卡.md")
        self.assertEqual(leftovers, [])

    def test_truncation_prefix(self):
        long_title = "超" * 100
        on_disk = ("超" * 66) + ".md"
        claimed, _ = match_titles_to_files([("c", long_title)], [on_disk])
        self.assertEqual(claimed["c"], on_disk)

    def test_unmatched_left_unclaimed(self):
        claimed, leftovers = match_titles_to_files([("c", "nope")], ["other.md"])
        self.assertNotIn("c", claimed)
        self.assertEqual(leftovers, ["other.md"])

    def test_truncation_ignores_short_prefix(self):
        # a short file stem that merely prefixes a longer, different title
        # must NOT be claimed via the truncation strategy
        claimed, leftovers = match_titles_to_files([("c", "abcdefghXYZ")], ["abcdefgh.md"])
        self.assertNotIn("c", claimed)
        self.assertEqual(leftovers, ["abcdefgh.md"])


    def test_slash_title_matches_exclamation_file(self):
        # Heptabase exports '/' in a title as '!' in the on-disk filename
        claimed, leftovers = match_titles_to_files(
            [("c", "Process / Thread")], ["Process ! Thread.md"])
        self.assertEqual(claimed["c"], "Process ! Thread.md")
        self.assertEqual(leftovers, [])

    def test_slash_title_excludes_trashed_via_leftover(self):
        # live claims its file; a trashed '/'-title card claims the '!' leftover
        files = ["活 ! 卡.md"]
        live, _ = match_titles_to_files([("live", "別的")], files)  # no match -> leftover
        claimed, leftovers = match_titles_to_files([("t", "活 / 卡")], files)
        self.assertEqual(claimed["t"], "活 ! 卡.md")


if __name__ == "__main__":
    unittest.main()
