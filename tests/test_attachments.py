import os, shutil, tempfile, unittest
from h2o.attachments import find_binaries
from h2o.names import RenameMap
from h2o.attachments import attach_key, register_attachments, copy_attachments


class TestAttachments(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _touch(self, rel):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(b"x")

    def test_finds_card_library_binaries_and_asset_dirs(self):
        self._touch("Card Library/卡.md")
        self._touch("Card Library/doc.pdf")
        self._touch("Card Library/卡-assets/img.png")
        self._touch("Whiteboard/主-assets/wb.png")
        found = {os.path.basename(p) for p in find_binaries(self.root)}
        self.assertEqual(found, {"doc.pdf", "img.png", "wb.png"})


class TestAttachKeying(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _touch(self, rel):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(b"x")
        return p

    def test_attach_key_is_relative_nfc_posix(self):
        src = self._touch("Whiteboard/主-assets/白板圖.png")
        self.assertEqual(attach_key(src, self.root), "Whiteboard/主-assets/白板圖.png")

    def test_register_then_copy_uses_registered_name_with_ext(self):
        a = self._touch("Card Library/卡-assets/img.png")
        b = self._touch("Whiteboard/主-assets/img.png")
        rm = RenameMap()
        bins = [a, b]
        register_attachments(bins, self.root, rm)
        # embed-resolution key -> registered vault name (with extension, deduped)
        self.assertEqual(rm.name("Card Library/卡-assets/img.png"), "img.png")
        self.assertEqual(rm.name("Whiteboard/主-assets/img.png"), "img 1.png")
        out = tempfile.mkdtemp()
        try:
            n = copy_attachments(bins, self.root, rm, out, dry_run=False)
            self.assertEqual(n, 2)
            self.assertTrue(os.path.exists(os.path.join(out, "Attachments", "img.png")))
            self.assertTrue(os.path.exists(os.path.join(out, "Attachments", "img 1.png")))
        finally:
            shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
