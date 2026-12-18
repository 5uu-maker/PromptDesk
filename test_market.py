import hashlib
import unittest

from library import current, entry
import market_protocol as mp


class Market(unittest.TestCase):
    def test_featured_roundtrip(self):
        rows = [r for pack in mp.FEATURED for r in mp.featured(pack)]
        self.assertEqual(len(rows), 9)
        rows[0].update(
            code=":private", history=["private"], images=["private"], uses=134
        )
        raw = mp.serialize(rows)
        self.assertNotIn(b"private", raw)
        decoded = mp.pack_rows(raw)
        self.assertEqual(list(map(current, rows)), list(map(current, decoded)))
        self.assertEqual(len(mp.merge(rows[:2], decoded + decoded)), 7)
        self.assertNotEqual(rows[0]["id"], decoded[0]["id"])
        self.assertEqual(
            len(mp.merge([entry("标题", "不同")], [entry("标题", "正文")])), 1
        )

    def test_reject_invalid(self):
        for raw in [
            b'{"data":{"rows":[]}}',
            b"[]",
            b'[{"title":"t","body":42}]',
            b'[{"title":"t","body":"a\\u0000b"}]',
            b" " * (mp.MAX_PACK + 1),
        ]:
            with self.assertRaises(ValueError):
                mp.pack_rows(raw)
        row = mp.pack_rows(
            b'[{"title":"test","body":"body","tags":["a","b"],"id":"other","code":":bad"}]'
        )[0]
        self.assertEqual(row["tags"], "a b")
        self.assertNotIn("code", row)
        self.assertNotEqual(row["id"], "other")

    def test_repos(self):
        self.assertEqual(
            mp.contents("example/tools", "examples/PromptDesk.json"),
            "https://api.github.com/repos/example/tools/contents/examples/PromptDesk.json",
        )
        for repo, path in [
            ("https://example.org", "a.json"),
            ("a/b", "../a.json"),
            ("user/repo", "a.json?ref=b"),
            ("x/y", "a.exe"),
        ]:
            with self.assertRaises(ValueError):
                mp.contents(repo, path)
        for url in [
            "http://release-assets.githubusercontent.com/afile",
            "https://release-assets.githubusercontent.com.evil.test/a",
            "https://admin@objects.githubusercontent.com/a",
        ]:
            self.assertFalse(mp.trusted_redirect(url))
        self.assertTrue(
            mp.trusted_redirect(
                "https://release-assets.githubusercontent.com/afile?x=abc"
            )
        )

    def test_release(self):
        repo = "example/tools"
        tag = "v3.10.0"
        name = "PromptDesk-3.10.0-Windows-x64-Setup.exe"
        fixture = b"MZoffline fixture"
        asset = dict(
            name=name,
            browser_download_url=f"https://github.com/{repo}/releases/download/{tag}/{name}",
            size=len(fixture),
            digest="sha256:" + hashlib.sha256(fixture).hexdigest(),
        )
        meta = dict(tag_name=tag, assets=[asset])
        info = mp.release(repo, meta)
        mp.verify(info, fixture)
        for raw in [fixture[:-1], fixture[:-1] + b"0"]:
            with self.assertRaises(ValueError):
                mp.verify(info, raw)
        self.assertIsNone(mp.release(repo, dict(meta, tag_name="v" + mp.VERSION)))
        for rejected in [
            dict(meta, draft=True),
            dict(meta, prerelease=True),
            dict(meta, assets=[]),
            dict(
                meta, assets=[dict(asset, browser_download_url="https://example.org/")]
            ),
            dict(meta, assets=[dict(asset, digest=None)]),
        ]:
            with self.assertRaises(ValueError):
                mp.release(repo, rejected)
