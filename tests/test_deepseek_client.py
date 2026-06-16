import unittest

from alert_agent.deepseek_client import _chat_endpoint, analyze_alert_messages, ingestion_advice_messages


class DeepSeekClientTests(unittest.TestCase):
    def test_chat_endpoint_accepts_base_url(self):
        self.assertEqual(_chat_endpoint("https://api.deepseek.com"), "https://api.deepseek.com/chat/completions")

    def test_chat_endpoint_accepts_full_endpoint(self):
        self.assertEqual(
            _chat_endpoint("https://api.deepseek.com/chat/completions"),
            "https://api.deepseek.com/chat/completions",
        )

    def test_alert_analysis_prompt_contains_alert_context(self):
        messages = analyze_alert_messages({"title": "CPU high", "severity": "critical"})
        joined = "\n".join(message["content"] for message in messages)
        self.assertIn("CPU high", joined)
        self.assertIn("排查步骤", joined)

    def test_ingestion_prompt_keeps_credentials_safe(self):
        messages = ingestion_advice_messages({"paths": [{"url": "http://127.0.0.1:8080/webhooks/aliyun"}]})
        joined = "\n".join(message["content"] for message in messages)
        self.assertIn("不要要求用户泄露账号密码或 AccessKey", joined)


if __name__ == "__main__":
    unittest.main()
