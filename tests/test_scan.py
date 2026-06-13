import os, shutil, tempfile, unittest
from tests.fixtures import write
from h2o.scan import scan_link_targets


class TestScan(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        for d in ("Card Library", "Text Element", "Journal"):
            os.makedirs(os.path.join(self.root, d))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_collects_decoded_nfc_targets(self):
        write(self.root, "Journal/2024-01-01.md",
              "[卡.md](../Card%20Library/%E5%8D%A1.md)\n"
              "[浮.md](../Text%20Element/%E6%B5%AE.md)\n")
        targets = scan_link_targets(self.root)
        self.assertIn("Card Library/卡.md", targets)
        self.assertIn("Text Element/浮.md", targets)

    def test_ignores_external(self):
        write(self.root, "Journal/x.md", "[a](https://e.com)\n<https://e.com>")
        self.assertEqual(scan_link_targets(self.root), set())


if __name__ == "__main__":
    unittest.main()
