import unittest
from library import check, empty, entry
import organize as op


class Organizer(unittest.TestCase):
    def setUp(self):
        self.a = dict(
            entry("a", "first", "工作/设计", "共享 旧"),
            code=":aa",
            uses=8,
            images=["/9j/"],
        )
        self.b = entry("b", "second", "工作/设计/封面")
        self.c = entry("c", "third", "工作室")
        self.ids = [self.a["id"], self.b["id"]]
        self.data = dict(
            empty(), rows=[self.a, self.b, self.c], stars=self.ids, recent=self.ids
        )

    def test_folder_operations(self):
        self.assertEqual(op.counts(self.data)["工作"], 2)
        d = op.change_folder(self.data, "", " 其他 / 文档 ")
        d = op.change_folder(d, "工作", "项目/团队")
        check(d)
        self.assertEqual(
            [x["cat"] for x in d["rows"]],
            ["项目/团队/设计", "项目/团队/设计/封面", "工作室"],
        )
        self.assertEqual(d["rows"][0]["history"][0]["row"]["cat"], "工作/设计")
        with self.assertRaises(ValueError):
            op.change_folder(d, "项目", None)
        with self.assertRaises(ValueError):
            op.change_folder(d, "项目", "项目/复制")
        with self.assertRaises(ValueError):
            op.change_folder(d, "项目", "工作室")
        self.assertNotIn(
            "其他/文档", op.folders(op.change_folder(d, "其他/文档", None))
        )

    def test_bulk_and_history(self):
        d = op.batch(self.data, self.ids, "add", "共享 新 新")
        self.assertEqual(d["rows"][0]["tags"], "共享 旧 新")
        d = op.batch(d, self.ids, "remove", "共享 旧")
        self.assertEqual(d["rows"][0]["tags"], "新")
        d = op.batch(d, self.ids, "replace", "单项")
        d = op.batch(d, self.ids, "pin", True)
        d = op.batch(d, self.ids, "move", "资料/待处理")
        for r in d["rows"][:2]:
            self.assertEqual(
                (r["cat"], r["tags"], r["pinned"]), ("资料/待处理", "单项", True)
            )
        d = op.batch(d, self.ids, "trash")
        check(d)
        self.assertEqual(d["stars"] + d["recent"], [])
        self.assertEqual(d["rows"], [self.c])
        self.assertEqual(d["trash"][0]["uses"], 8)
        self.assertEqual(d["trash"][0]["images"], self.a["images"])
        self.assertEqual(d["trash"][0]["code"], ":aa")
        self.assertEqual(self.a["tags"], "共享 旧")
        self.assertNotIn("history", self.a)

    def test_sort_and_combine(self):
        d = op.reorder(self.data, self.ids[::-1], None)
        self.assertEqual(d["rows"], [self.c, self.a, self.b])
        d = op.reorder(d, self.ids, self.c["id"])
        self.assertEqual(d, self.data)
        self.assertEqual(op.compose(d["rows"], "\n"), "first\nsecond\nthird")

    def test_duplicates(self):
        t = "请为新用户编写一份简明易懂的使用指南，按步骤说明操作流程，列出常见问题。"
        rows = [
            entry(str(i), s)
            for i, s in enumerate([t, t + " ", "不同", t.replace("新", "老")])
        ]
        self.assertEqual(
            [(i, j) for _, i, j in op.similar(rows)], [(0, 1), (0, 3), (1, 3)]
        )
        self.assertEqual(len(op.similar(rows, 1)), 1)
