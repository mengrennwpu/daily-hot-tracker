import json
import unittest
from unittest.mock import patch

from feishu import FeishuBot
from fetchers.base import ContentItem


class FeishuSigningTests(unittest.TestCase):
    @patch.object(FeishuBot, "_send", return_value=True)
    def test_large_digest_fits_one_card_without_duplicate_stories(self, send):
        items = [ContentItem(id=str(i), title=f"条目 {i:02d} " + "标题" * 40,
                             url=f"https://example.invalid/{i}", source="测试来源",
                             ai_category="论文研究", ai_summary="摘要" * 70)
                 for i in range(50)]
        self.assertTrue(FeishuBot().send_daily_digest(items, day="2026-11-28"))
        send.assert_called_once()
        payload = send.call_args.args[0]
        self.assertLessEqual(len(json.dumps(payload).encode()), 19500)
        rendered = json.dumps(payload, ensure_ascii=False)
        for i in range(50):
            self.assertEqual(rendered.count(f"条目 {i:02d} "), 1)
        self.assertIn("2026-11-28 · AI 每日精选", rendered)
        self.assertIn("今日必读", rendered)

    @patch("feishu.requests.post")
    @patch("time.time", return_value=1700000000.75)
    def test_signs_request_using_configured_secret(self, _clock, post):
        post.return_value.json.return_value = {"code": 0}
        with patch("feishu.config.FEISHU_WEBHOOK_SECRET", "test-secret", create=True):
            bot = FeishuBot("https://example.invalid/hook")
            self.assertTrue(bot.send_text("日报"))

        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload.get("timestamp"), "1700000000")
        self.assertEqual(payload["sign"], "mbm4Y4oluIPQ00qlBIhX8vAZ0EKv3nw0LuTb91jPL84=")
        self.assertEqual(payload["content"], {"text": "日报"})

    @patch("feishu.requests.post")
    def test_omits_signature_without_secret(self, post):
        post.return_value.json.return_value = {"StatusCode": 0}
        with patch("feishu.config.FEISHU_WEBHOOK_SECRET", "", create=True):
            bot = FeishuBot("https://example.invalid/hook")
            self.assertTrue(bot.send_text("日报"))

        self.assertEqual(post.call_args.kwargs["json"], {
            "msg_type": "text",
            "content": {"text": "日报"},
        })
