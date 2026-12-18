import json
import unittest

import ai_protocol as ai
import ai_tools


class Protocol(unittest.TestCase):
    def setUp(self):
        self.meta = dict(title="摘要", cat="工作", tags=["属性", "属性"])
        self.doc = dict(
            id="private-id",
            title="标题",
            body="private-body",
            cat="测试",
            tags="标签",
            code=":private",
        )

    def test_optimize_and_reverse(self):
        self.assertTrue(callable(ai_tools.assist))
        for mode in ai.MODES:
            payload = ai.request(mode, {"source": "content"})
            self.assertIn(ai.MODES[mode], payload)
            if mode == ai.META:
                self.assertNotIn("body", ai.result(ai.dumps(self.meta), mode))
                continue
            template = ai.dumps(dict(self.meta, body="内容【主题】"))
            body = "" if mode == ai.REVERSE else "旧文【主题】"
            out = ai.result(template, mode, body)
            self.assertEqual(out["tags"], "属性")
            self.assertEqual(out["body"], "内容【主题】")
            if mode != ai.REVERSE:
                with self.assertRaises(ValueError):
                    ai.result(template, mode, "【主题】【主题】")

    def test_search(self):
        rows = [self.doc] * ai.LIMIT + [dict(self.doc, title="小红书", id="abc")]
        candidates = ai.candidates(rows, "帮我找小红书提示词")
        self.assertEqual(candidates[0]["id"], "abc")
        self.assertEqual(len(candidates), ai.LIMIT)
        docs = ai.documents(candidates, False)
        self.assertNotIn("private", ai.dumps(docs))
        self.assertEqual(ai.documents(candidates, True)[0]["excerpt"], "private-body")
        self.assertEqual(
            ai.result('{"matches":[1,2,1]}', ai.SEARCH, rows=candidates),
            ["abc", "private-id"],
        )
        for bad in [0, -1, True, "2", ai.LIMIT + 1]:
            with self.assertRaises(ValueError):
                ai.result(ai.dumps({"matches": [bad]}), ai.SEARCH, rows=candidates)

    def test_services(self):
        message = {"content": "answer"}
        for provider, (base, env, model) in ai.SERVICES.items():
            if not base:
                continue
            url, headers, data = ai.api_call(
                provider, model, "test-secret", "input text", ai.META
            )
            self.assertNotIn("test-secret", url)
            self.assertNotIn(b"test-secret", data)
            self.assertIn(b"input text", data)
            self.assertEqual(bool(headers), bool(env))
            if env:
                with self.assertRaises(ValueError):
                    ai.api_call(provider, model, "invalid\nheader", "prompt", ai.META)
            with self.assertRaises(ValueError):
                ai.api_call(provider, "../other", "secret", "prompt", ai.META)
            result = {"choices": [{"message": message}]}
            if provider == "Gemini":
                result = {"candidates": [{"content": {"parts": [{"text": "answer"}]}}]}
            elif provider == "Ollama":
                self.assertEqual(json.loads(data)["format"], ai.schema(ai.META))
                result = {"message": message}
            self.assertEqual(ai.extract(provider, ai.dumps(result)), "answer")
