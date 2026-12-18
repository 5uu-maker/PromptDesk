import tempfile
import unittest
from pathlib import Path
from library import Library, current, entry, filter_rows, read_library, empty
from exchange import export_file, plan
from openpyxl import Workbook, load_workbook


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Library(self.root / "data")
        self.rows = [
            entry("长文", "第一行\n## 示例\n~~~\n\n【产品】\n", "分类", "文字 🎉"),
            entry("=1+1", "=SUM(1,2)"),
            entry("长文", "{{保留双括号}}"),
        ]

    def test_exchange(self):
        for ext in [".xlsx", ".json", ".md"]:
            with self.subTest(ext=ext):
                p = self.root / ("sample" + ext)
                raw = self.rows + [
                    dict(
                        entry("模板", "【主题】"),
                        history=[
                            {
                                "at": "2026-01-01",
                                "row": current(entry("old", "private")),
                            }
                        ],
                    )
                ]
                export_file(p, raw)
                result, skipped, errors = plan([p, p], [])
                self.assertEqual((skipped, errors), (4, []))
                self.assertEqual(list(map(current, result)), list(map(current, raw)))
                self.assertTrue(all("history" not in x for x in result))
                self.assertEqual(len(set(x["id"] for x in result)), 4)
                self.assertEqual(plan([p], raw), ([], 4, []))
                if ext == ".xlsx":
                    w = load_workbook(p)
                    self.assertEqual(w.active["D3"].data_type, "s")
                    w.close()

    def test_sheet_mapping(self):
        w = Workbook()
        for r in [
            ["内容", "标题", "分类"],
            ["正文", "标题", "甲"],
            ["=1+2", "公式", "甲"],
            ["无标题", None, "乙"],
        ]:
            w.active.append(r)
        p = self.root / "t.xlsx"
        w.save(p)
        w.close()
        rows, n, errors = plan([p], [])
        self.assertEqual((len(rows), n, len(errors)), (1, 0, 2))
        self.assertEqual(current(rows[0]), current(entry("标题", "正文", "甲")))

    def test_long_excel(self):
        p = self.root / "big.xlsx"
        p.write_bytes(b"old")
        with self.assertRaises(ValueError):
            export_file(p, [entry("a", "字" * 32768)])
        self.assertEqual(p.read_bytes(), b"old")

    def test_plain_markdown(self):
        p = self.root / "笔记.md"
        p.write_text("# 正文\n## 第二节", encoding="utf8")
        self.assertEqual(plan([p], [])[0][0]["title"], "笔记")

    def test_restore_and_favorites(self):
        db = self.db
        ident = db.change(self.rows[0])
        row = db.d["rows"][0]
        db.prefs_save(dict(stars=[ident], recent=[ident]))
        db.change(dict(row, title="新标题"), row)
        db.reload()
        changed = db.d["rows"][0]
        self.assertEqual(changed["history"][0]["row"], current(row))
        for g in ["recent", "stars"]:
            self.assertEqual(filter_rows(db.d, g, "新标题", db.prefs), [changed])
        db.delete(changed)
        db.reload()
        self.assertEqual(db.d["trash"], [changed])
        self.assertFalse(db.prefs["stars"])
        db.change(changed, changed, True)
        self.assertEqual(db.d["rows"][0], changed)
        snapshot = db.raw
        db.save(empty())
        self.assertIn(snapshot, [p.read_bytes() for p in db.backups.glob("*.json")])
        db.save(read_library(snapshot))
        self.assertEqual(db.raw, snapshot)

    def test_external_changes_and_duplicate_ids(self):
        with self.assertRaises(ValueError):
            self.db.save(dict(empty(), rows=self.rows + self.rows))
        self.db.file.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.db.save(empty())
        self.assertEqual(self.db.file.read_bytes(), b"changed")
