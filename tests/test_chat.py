import json
import unittest
from unittest.mock import patch

import httpx

from backend.main import create_app
from llm_client import SYSTEM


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

    async def ask(self, question, session="s1", user="u1"):
        return await self.client.post("/chat", json={
            "session_id": session, "runtime_user_id": user, "user_message": question,
            "runtime_member_level": "gold", "runtime_context": {"page": "checkout"},
        })

    async def test_endpoints_and_validation(self):
        self.assertEqual((await self.client.get("/health")).json()["lesson"], "02")
        self.assertEqual((await self.client.get("/capabilities")).json()["history_rounds"], 3)
        self.assertEqual((await self.ask("  ")).status_code, 422)
        self.assertEqual((await self.client.post("/chat", json={})).status_code, 422)
        self.post.assert_not_called()

    async def test_three_rounds_and_runtime_fields(self):
        for n in range(1, 6):
            response = (await self.ask(str(n))).json()
            self.assertEqual(response["session_state"]["message_count"], n)
        self.assertEqual(response["answer"], "收到5")
        self.assertEqual(response["session_state"]["runtime_context"]["member_level"], "gold")
        self.assertEqual([m["content"] for m in self.requests[-1]],
                         [SYSTEM, "2", "收到2", "3", "收到3", "4", "收到4", "5"])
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
                         [SYSTEM, "开始", "收到开始", "重试"])

    async def test_missing_key(self):
        with patch.dict("os.environ", {"AGENT_OPENAI_API_KEY": ""}):
            self.assertEqual((await self.ask("你好")).status_code, 503)
        self.post.assert_not_called()
