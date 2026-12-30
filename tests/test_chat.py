import json
import unittest
from unittest.mock import patch

import httpx

from backend.agents.intent_rules import match_intent
from backend.models.answer_client import CUSTOMER_PROMPT
from backend.main import create_app


class ChatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)
        self.requests = []
        self.prediction = {
            "intent": "general_chat",
            "confidence": 0.88,
            "explanation": "日常交流",
            "sentiment": "neutral",
        }
        self.answer = None
        self.enterContext(
            patch.dict(
                "os.environ",
                {
                    "AGENT_OPENAI_API_KEY": "test-only",
                    "AGENT_OPENAI_BASE_URL": "https://example.invalid/v1",
                    "AGENT_OPENAI_MODEL": "test-model",
                    "AGENT_CLASSIFIER_MODEL": "small-model",
                },
            )
        )
        self.post = self.enterContext(patch("llm_client.httpx.post", side_effect=self.reply))

    def reply(self, url, **kwargs):
        self.assertEqual(url, "https://example.invalid/v1/chat/completions")
        body = kwargs["json"]
        messages = body["messages"]
        self.requests.append(messages)
        if body["model"] == "small-model":
            self.assertEqual(len(messages), 2)
            result = self.prediction
        else:
            self.assertEqual(body["model"], "test-model")
            result = self.answer or {
                "answer": "收到" + messages[-1]["content"],
                "sentiment": "neutral",
            }
        answer = result if isinstance(result, str) else json.dumps(result)
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": answer}}]},
        )

    async def ask(self, question, session="s1", user="u1", **options):
        return await self.client.post(
            "/chat",
            json={
                "session_id": session,
                "runtime_user_id": user,
                "user_message": question,
                "runtime_member_level": "gold",
                "runtime_context": {"page": "checkout"},
                **options,
            },
        )

    async def test_endpoints_and_validation(self):
        self.assertEqual((await self.client.get("/health")).json()["lesson"], "04")
        caps = (await self.client.get("/capabilities")).json()
        self.assertEqual(caps["history_rounds"], 3)
        self.assertEqual(caps["lesson"]["number"], 4)
        self.assertTrue(caps["features"]["structured_intent"])
        self.assertTrue(caps["features"]["reasoning_summary"])
        self.assertFalse(caps["features"]["tool_calls"])
        self.assertEqual((await self.ask("你好", reasoning_view="invalid")).status_code, 422)
        self.assertEqual((await self.ask("  ")).status_code, 422)
        self.assertEqual((await self.client.post("/chat", json={})).status_code, 422)
        self.post.assert_not_called()

    async def test_customer_role_and_business_boundary(self):
        question = "我是会员，这张优惠券能和满减一起用吗？"
        data = (await self.ask(question, runtime_nickname="测试昵称")).json()
        system, user = self.requests[-1]
        self.assertEqual(system["role"], "system")
        self.assertIn("小哲电商", system["content"])
        self.assertIn("未经核实", system["content"])
        self.assertEqual(user, {"role": "user", "content": question})
        for value in ("gold", "checkout", "测试昵称"):
            self.assertNotIn(value, system["content"])
        self.assertEqual(
            set(data),
            {
                "session_id",
                "answer",
                "session_state",
                "reasoning_summary",
                "intent",
                "intent_result",
            },
        )
        state = data["session_state"]
        self.assertEqual(state["agent_version"], "lesson-04-intent-structured-output")
        self.assertEqual(
            state["llm_customer_boundary"],
            {
                "answer_source": "llm_only",
                "promotion_rules": "not_connected",
                "order_logistics": "not_connected",
                "refund_policy": "not_connected",
                "business_tools": "not_connected",
            },
        )
        self.assertTrue(data["reasoning_summary"])
        self.assertNotIn(question, "".join(data["reasoning_summary"]))

    async def test_summary_visibility_does_not_change_source(self):
        for options in ({"reasoning_view": "off"}, {"debug": False}):
            data = (await self.ask("能退款吗？", **options)).json()
            self.assertEqual(data["reasoning_summary"], [])
            boundary = data["session_state"]["llm_customer_boundary"]
            self.assertEqual(boundary["answer_source"], "llm_only")
        for view in ("summary", "teaching"):
            data = (await self.ask("物流到哪了？", reasoning_view=view)).json()
            self.assertTrue(data["reasoning_summary"])

    async def test_three_rounds_and_runtime_fields(self):
        for n in range(1, 6):
            response = (await self.ask(str(n))).json()
            self.assertEqual(response["session_state"]["message_count"], n)
        self.assertIn("3 轮", "".join(response["reasoning_summary"]))
        self.assertEqual(response["answer"], "收到5")
        self.assertEqual(response["session_state"]["runtime_context"]["member_level"], "gold")
        self.assertEqual(
            [m["content"] for m in self.requests[-1][1:]],
            ["2", "收到2", "3", "收到3", "4", "收到4", "5"],
        )
        self.assertNotIn("checkout", json.dumps(self.requests))

    async def test_user_and_session_isolation(self):
        await self.ask("第一条")
        for session, user in [("s2", "u1"), ("s1", "u2")]:
            data = (await self.ask("新问题", session, user)).json()
            self.assertEqual(data["session_state"]["message_count"], 1)
            self.assertEqual(len(self.requests[-1]), 2)
        self.assertEqual((await self.ask("继续")).json()["session_state"]["message_count"], 2)
        self.assertEqual(self.requests[-1][1]["content"], "第一条")

    async def test_failed_turn_is_not_saved(self):
        await self.ask("开始")
        self.post.side_effect = httpx.ReadTimeout("timeout")
        failure = (await self.ask("失败")).json()
        self.assertFalse(failure["session_state"]["model_answer"]["used_model"])
        self.assertEqual(failure["session_state"]["message_count"], 1)
        self.post.side_effect = self.reply
        data = (await self.ask("重试")).json()
        self.assertEqual(data["session_state"]["message_count"], 2)
        self.assertEqual(
            [m["content"] for m in self.requests[-1][1:]], ["开始", "收到开始", "重试"]
        )

    async def test_missing_key(self):
        with patch.dict("os.environ", {"AGENT_OPENAI_API_KEY": ""}):
            data = (await self.ask("需要帮忙")).json()
        self.assertEqual(data["intent"], "unknown")
        self.assertEqual(data["intent_result"]["source"], "rules_fallback")
        state = data["session_state"]
        self.assertIsNone(state["sentiment"])
        self.assertEqual(state["llm_customer_boundary"]["answer_source"], "fallback")
        self.assertFalse(state["model_answer"]["used_model"])
        self.post.assert_not_called()

    async def test_rule_skips_classifier_but_still_calls_answer_model(self):
        for sentiment, question in [
            ("neutral", "请问怎么退货？"),
            ("negative", "太失望了，耳机坏了，我要退货！"),
        ]:
            self.answer = {"answer": "请查看售后选项。", "sentiment": sentiment}
            data = (await self.ask(question)).json()
            self.assertEqual(data["intent"], "refund_request")
            self.assertEqual(data["intent_result"]["source"], "rules")
            self.assertIn("退货", data["intent_result"]["matched_keywords"])
            self.assertIsNone(data["intent_result"]["sentiment"])
            self.assertEqual(data["session_state"]["sentiment"], sentiment)
            self.assertIn("refund_request", self.requests[-1][0]["content"])
            self.assertTrue(self.requests[-1][0]["content"].startswith(CUSTOMER_PROMPT))
        self.assertEqual(self.post.call_count, 2)

    async def test_classifier_sentiment_wins(self):
        self.prediction = '```json\n{"intent":"order_query","confidence":0.8,"sentiment":"positive","explanation":"咨询配送"}\n```'
        data = (await self.ask("不是要退款，我想看物流，辛苦了！")).json()
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual(data["intent"], "order_query")
        self.assertEqual(data["intent_result"]["source"], "classifier")
        self.assertEqual(data["session_state"]["sentiment"], "positive")
        self.assertEqual(data["session_state"]["model_answer"]["sentiment"], "positive")
        self.assertIn("positive", self.requests[1][0]["content"])

    async def test_invalid_classifier_reply(self):
        for bad in [{"intent": "approve_refund"}, {"confidence": 2}, {"sentiment": "angry"}]:
            self.prediction = {**self.prediction, **bad}
            data = (await self.ask("帮我看看这个")).json()
            self.assertEqual(data["intent"], "unknown")
            self.assertEqual(data["intent_result"]["source"], "rules_fallback")
            self.assertTrue(data["session_state"]["model_answer"]["used_model"])

    async def test_invalid_reply_uses_safe_text(self):
        for bad in [
            "已退款",
            {"answer": " ", "sentiment": "neutral"},
            {"answer": "已退款", "sentiment": "angry"},
        ]:
            self.answer = bad
            data = (await self.ask("我要退款")).json()
            self.assertIn("无法核实", data["answer"])
            self.assertEqual(data["session_state"]["message_count"], 0)
            self.assertIsNone(data["session_state"]["sentiment"])
            self.assertFalse(data["session_state"]["model_answer"]["used_model"])


class IntentTests(unittest.TestCase):
    def test_priority(self):
        for message, expected in [
            ("我要投诉，要求退款", "complaint"),
            ("快递太慢，直接退款", "refund_request"),
            ("查一下物流", "order_query"),
            ("耳机有什么优惠", "promotion_consult"),
            ("推荐一个音箱", "product_consult"),
            ("你好", "general_chat"),
        ]:
            self.assertEqual(match_intent(message).intent, expected)

    def test_ambiguous_or_negated(self):
        for text in (
            "耳机",
            "订单",
            "你好，我这个能换吗",
            "不需要退款",
            "不是要投诉",
            "发货时间和优惠条件呢",
        ):
            self.assertIsNone(match_intent(text))
