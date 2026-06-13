import os, shutil, tempfile, unittest
from h2o.attachments import find_binaries


class TestAttachments(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _touch(self, rel):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(b"x")

    def test_finds_card_library_binaries_and_asset_dirs(self):
        self._touch("Card Library/卡.md")
        self._touch("Card Library/doc.pdf")
        self._touch("Card Library/卡-assets/img.png")
        self._touch("Whiteboard/主-assets/wb.png")
        found = {os.path.basename(p) for p in find_binaries(self.root)}
        self.assertEqual(found, {"doc.pdf", "img.png", "wb.png"})


if __name__ == "__main__":
    unittest.main()
