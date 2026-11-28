import unittest
from unittest.mock import patch

from feishu import FeishuBot


class FeishuSigningTests(unittest.TestCase):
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
