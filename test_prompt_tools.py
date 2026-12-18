import unittest
import json
from prompt_tools import parse, fill, ai_request, ai_result


class TemplateTests(unittest.TestCase):
    def test_parameter_types(self):
        body = "以【主题】为题，写【字数=800】字，语气【风格|亲切|简练】，收尾呼应【主题】。"
        fields = parse(body)
        self.assertEqual(list(fields), ["主题", "字数", "风格"])
        self.assertEqual(fields["风格"], ("亲切", ["亲切", "简练"]))
        self.assertEqual(fields["字数"], ("800", []))
        result = fill(body, {"主题": "花", "字数": "200", "风格": "简练"})
        self.assertEqual(result, "以花为题，写200字，语气简练，收尾呼应花。")

    def test_partial_and_literal(self):
        self.assertEqual(
            fill("【a】【b】", {"a": "【b】\\1\nx", "b": "y"}), "【b】\\1\nxy"
        )
        self.assertEqual(fill("【a】【b】", {"b": "hi"}, False), "【a】hi")
        with self.assertRaises(ValueError):
            fill("【a】", {"a": "  "})

    def test_conflict(self):
        with self.assertRaises(ValueError):
            parse("【b=1】与【b=2】")
        self.assertEqual(parse("【b】【b=2】")["b"][0], "2")
        self.assertFalse(parse("没有变量的普通文章"))

    def test_ai_keeps_fields(self):
        text = "请写【主题】和【主题】"
        self.assertEqual(
            json.loads(ai_request(text).splitlines()[-1]), {"source": text}
        )
        raw = json.dumps(
            dict(
                title="  短文 ",
                tags=["创作", "写作", "创作"],
                body="介绍【主题】，结尾点明【主题】。",
            )
        )
        self.assertEqual(ai_result(raw, text)["tags"], "创作 写作")
        with self.assertRaises(ValueError):
            ai_result(raw, "【主题】")

    def test_ai_reject_invalid(self):
        for broken in [
            "{}",
            "invalid",
            "[]",
            json.dumps(dict(title="示例", tags=["正常"], body="")),
        ]:
            with self.assertRaises(ValueError):
                ai_result(broken, "草稿")
        with self.assertRaises(ValueError):
            ai_request("  ")
