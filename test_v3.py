import base64
import json
import tempfile
import unittest
from pathlib import Path
from PySide6.QtGui import QImage
from gallery import preview
from library import Library, categories, filter_rows, read_library
from preferences import exclusions
from words import tr, set_language
from vault import MAGIC


class Upgrade(unittest.TestCase):
    def test_conflicting_shortcuts(self):
        from unittest.mock import Mock
        from shortcuts import register_combo

        api = Mock()
        api.RegisterHotKey.side_effect = [False, True, False, False, True]
        self.assertEqual(register_combo(api, 1, 1, 83, "S"), "Ctrl+Alt+Shift+S")
        self.assertEqual(register_combo(api, 1, 2, 32, "Space"), "")
        self.assertEqual(register_combo(api, 1, 2, 32, "Space"), "Ctrl+Alt+Space")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.db = Library(self.home)

    def test_existing_library_and_usage(self):
        db = self.db
        old = json.loads(db.raw)
        old["format"] = "PromptDesk-2.4"
        db.file.write_bytes(json.dumps(old).encode())
        db.reload()
        r = db.d["rows"][1]
        db.used(r["id"])
        db.change(dict(r, cat="One/Two/Three"), r)
        self.assertIn("One/Two", categories(db.d))
        now = filter_rows(db.d, "cat/One", "", db.prefs)[0]
        self.assertEqual(
            (now["uses"], now["code"], len(now["history"])), (1, ":xhs", 1)
        )
        self.assertEqual(read_library(db.raw), db.d)

    def test_encryption(self):
        db = self.db
        secret = "demo-password-123"
        db.protect(secret)
        self.assertTrue(db.raw.startswith(MAGIC))
        self.assertNotIn(b":xhs", db.raw)
        with self.assertRaises(ValueError):
            Library(self.home, "invalid password")
        with self.assertRaises(ValueError):
            db.open_data(db.raw[:-1] + bytes([db.raw[-1] ^ 1]))
        db.used(db.d["rows"][0]["id"])
        other = Library(self.home, secret)
        self.assertEqual(other.d, db.d)
        other.protect(None)
        self.assertEqual(Library(self.home).d, db.d)

    def test_image(self):
        file = self.home / "sample.png"
        img = QImage(1800, 90, QImage.Format_RGB32)
        img.fill(0xFF304060)
        self.assertTrue(img.save(str(file), "PNG"))
        data = preview(file)
        self.assertEqual(QImage.fromData(base64.b64decode(data)).width(), 1440)
        r = self.db.d["rows"][0]
        self.db.change(dict(r, images=[data]), r)
        self.assertEqual(read_library(self.db.raw)["rows"][0]["images"], [data])

    def test_preferences(self):
        self.assertEqual(exclusions("A, B.EXE; a"), {"a.exe", "b.exe"})
        self.addCleanup(set_language, "zh")
        set_language("en")
        self.assertEqual(tr("整理提示词"), "Organize")
        self.assertEqual(tr("模板市场与分享"), "Templates & sharing")
