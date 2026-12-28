import json
import unittest
from unittest.mock import patch

import httpx

from backend.agents.customer_service_agent import CUSTOMER_PROMPT
from backend.main import create_app


class ChatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)
        self.requests = []
        self.enterContext(patch.dict("os.environ", {
            "AGENT_OPENAI_API_KEY": "test-only",
            "AGENT_OPENAI_BASE_URL": "https://example.invalid/v1",
            "AGENT_OPENAI_MODEL": "test-model",
        }))
        self.post = self.enterContext(patch("llm_client.httpx.post", side_effect=self.reply))

    def reply(self, url, *, json, **kwargs):
        self.assertEqual(url, "https://example.invalid/v1/chat/completions")
        messages = json["messages"]
        self.requests.append(messages)
        answer = "收到" + messages[-1]["content"]
        return httpx.Response(
            200, request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": answer}}]},
        )

    async def ask(self, question, session="s1", user="u1", **options):
        return await self.client.post("/chat", json={
            "session_id": session, "runtime_user_id": user, "user_message": question,
            "runtime_member_level": "gold", "runtime_context": {"page": "checkout"},
            **options,
        })

    async def test_endpoints_and_validation(self):
        self.assertEqual((await self.client.get("/health")).json()["lesson"], "03")
        caps = (await self.client.get("/capabilities")).json()
        self.assertEqual(caps["history_rounds"], 3)
        self.assertEqual(caps["lesson"]["number"], 3)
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
        self.assertEqual(set(data), {"session_id", "answer", "session_state", "reasoning_summary"})
        state = data["session_state"]
        self.assertEqual(state["agent_version"], "lesson-03-llm-customer-boundary")
        self.assertEqual(state["llm_customer_boundary"], {
            "answer_source": "llm_only",
            "promotion_rules": "not_connected",
            "order_logistics": "not_connected",
            "refund_policy": "not_connected",
            "business_tools": "not_connected",
        })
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
        self.assertIn("3 轮", response["reasoning_summary"][0])
        self.assertEqual(response["answer"], "收到5")
        self.assertEqual(response["session_state"]["runtime_context"]["member_level"], "gold")
        self.assertEqual([m["content"] for m in self.requests[-1]],
                         [CUSTOMER_PROMPT, "2", "收到2", "3", "收到3", "4", "收到4", "5"])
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
        self.assertEqual((await self.ask("失败")).status_code, 503)
        self.post.side_effect = self.reply
        data = (await self.ask("重试")).json()
        self.assertEqual(data["session_state"]["message_count"], 2)
        self.assertEqual([m["content"] for m in self.requests[-1]],
                         [CUSTOMER_PROMPT, "开始", "收到开始", "重试"])

    async def test_missing_key(self):
        with patch.dict("os.environ", {"AGENT_OPENAI_API_KEY": ""}):
            self.assertEqual((await self.ask("你好")).status_code, 503)
        self.post.assert_not_called()
