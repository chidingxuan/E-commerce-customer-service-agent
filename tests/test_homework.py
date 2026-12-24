import unittest
from unittest.mock import patch

import homework
from llm_client import SYSTEM, extract_assistant_message, extract_token


class HomeworkTests(unittest.TestCase):
    def test_window_and_usage(self):
        replies = [
            {"choices": [{"message": {"content": f"回复{i}"}}], "usage": {"total_tokens": i}}
            for i in range(1, 6)
        ]
        del replies[0]["usage"]
        with (
            patch("builtins.input", side_effect=[" ", "1", "2", "3", "4", "5", "QUIT"]),
            patch("homework.call_chat_model", side_effect=replies) as model,
            patch("builtins.print") as output,
        ):
            self.assertEqual(homework.main(), 0)
        self.assertEqual(model.call_count, 5)
        last = model.call_args.args[0]
        self.assertEqual([m["content"] for m in last], [
            SYSTEM, "2", "回复2", "3", "回复3", "4", "回复4", "5"
        ])
        output.assert_any_call("本次对话已报告的 Token 用量为 14")
        output.assert_any_call("另有 1 轮未报告用量。")

    def test_malformed_response(self):
        with self.assertRaises(RuntimeError):
            extract_assistant_message({"choices": []})
        self.assertIsNone(extract_token({"usage": {"total_tokens": -1}}))
