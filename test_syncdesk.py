import unittest
from pathlib import Path
import tempfile
from unittest.mock import patch

import syncdesk as s
from library import Library, entry, empty, encode
from vault import Vault


class SyncTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.path = Path(home.name)
        self.db = Library(self.path / "data")
        self.dest = s.Folder(str(self.path), self.db.home)

    def test_local_checked_writes(self):
        with self.assertRaises(ValueError):
            s.Folder(str(self.db.home), self.db.home)
        first = self.dest.read()
        s.upload(self.dest, first, self.db.raw)
        old = self.dest.read()
        self.assertEqual(s.decode(self.db, old), self.db.d)
        self.db.change(entry("新标题", "测试"))
        with self.assertRaises(ValueError):
            s.check_local(self.db, old.raw)
        with self.assertRaises(ValueError):
            s.upload(self.dest, first, self.db.raw)
        s.snapshot(self.db, old.raw, "remote")
        s.upload(self.dest, old, self.db.raw)
        self.assertEqual(self.dest.read().raw, self.db.raw)
        self.assertEqual(next(self.db.backups.glob("sync-*")).read_bytes(), old.raw)
        self.assertFalse(self.dest.path.with_suffix(".lock").exists())

    def test_conflict_detection_and_diff(self):
        left = self.db.d
        right = dict(left, rows=[dict(left["rows"][0], body="改写")])
        self.assertEqual(s.compare(left, right, ""), s.CONFLICT)
        self.assertIn("只有同步端", s.compare(left, right, s.digest(left)))
        self.assertIn("只有本机", s.compare(left, right, s.digest(right)))
        self.assertIn("同编号内容或属性不同  1 条", s.summary(left, right, ""))
        self.assertIn("一致", s.summary(left, left, ""))
        self.assertIn("暂无", s.summary(left, None, ""))

    def test_encryption_boundaries(self):
        raw = encode(empty())
        v = Vault("unit-test-only")
        remote = s.Version(v.seal(raw))
        with self.assertRaises(ValueError):
            s.decode(self.db, remote)
        self.db.vault = Vault("unit-test-only")
        self.db.save(self.db.d)
        self.assertEqual(s.decode(self.db, remote), empty())
        for bad in [raw, Vault("wrong").seal(raw), remote.raw[:-1]]:
            with self.assertRaises(ValueError):
                s.decode(self.db, s.Version(bad))

    @patch("syncdesk.HTTPSConnection")
    def test_http_preconditions(self, mock):
        for url in (
            "http://example.test",
            "https://a:b@example.test/",
            "https://example.test/path?token=abc",
        ):
            with self.assertRaises(ValueError):
                s.WebDAV(url, "", "")
        endpoint = s.WebDAV("https://example.test/资料/", "test", "dummy")
        response = mock.return_value.getresponse.return_value
        response.status = 404
        seen = endpoint.read()
        self.assertIsNone(seen.raw)
        response.status = 201
        endpoint.put(seen, b"abc")
        request = mock.return_value.request
        self.assertEqual(request.call_args.kwargs["headers"]["If-None-Match"], "*")
        self.assertTrue(request.call_args.args[1].endswith("/" + s.NAME))
        response.status = 200
        response.getheader.return_value = '"1"'
        response.read.return_value = b"abc"
        seen = endpoint.read()
        self.assertEqual(seen.raw, b"abc")
        response.status = 412
        with self.assertRaises(ValueError):
            endpoint.put(seen, b"def")
        self.assertEqual(request.call_args.kwargs["headers"]["If-Match"], '"1"')
        for tag in ("", 'W/"x"', "*"):
            with self.assertRaises(ValueError):
                endpoint.put(s.Version(b"abc", tag), b"def")
        response.status = 302
        with self.assertRaises(ValueError):
            endpoint.read()
        self.assertTrue(mock.return_value.close.called)
