import os, json, shutil, tempfile, unittest
from tests.fixtures import write, pm, UUID, BASE
from h2o.model import detect_markdown_root, load_backup, MD_FOLDERS


class TestModel(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_detect_root_real_layout(self):
        os.makedirs(os.path.join(self.dir, "Card Library"))
        self.assertEqual(detect_markdown_root(self.dir), self.dir)

    def test_detect_root_sample_layout(self):
        sub = os.path.join(self.dir, "markdown-export")
        os.makedirs(os.path.join(sub, "Card Library"))
        self.assertEqual(detect_markdown_root(self.dir), sub)

    def test_load_indexes_and_trashed(self):
        data = {"cardList": [
            {**BASE, "id": UUID(1), "title": "Live", "content": pm("a"), "isTrashed": False},
            {**BASE, "id": UUID(2), "title": "Dead", "content": pm("b"), "isTrashed": True}]}
        with open(os.path.join(self.dir, "All-Data.json"), "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.makedirs(os.path.join(self.dir, "Card Library"))
        m = load_backup(self.dir)
        self.assertEqual(m.md_root, self.dir)
        self.assertIn(UUID(1), m.cards)
        self.assertTrue(m.is_trashed("card", UUID(2)))
        self.assertFalse(m.is_trashed("card", UUID(1)))


if __name__ == "__main__":
    unittest.main()
