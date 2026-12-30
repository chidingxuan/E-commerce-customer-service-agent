"""意图识别、客服回答和会话状态。"""

from collections import defaultdict
from threading import Lock

from backend.agents.intent_rules import match_intent
from backend.api.schemas import ChatRequest, ChatResponse
from backend.models.answer_client import compose_grounded_answer
from backend.models.classifier_client import classify_intent_with_model
from llm_client import Message

SessionKey = tuple[str, str]
AGENT_VERSION = "lesson-04-intent-structured-output"


class Lesson04Agent:
    def __init__(self) -> None:
        self._messages_by_session: dict[SessionKey, list[Message]] = {}
        self._message_count_by_session: dict[SessionKey, int] = {}
        self._locks = defaultdict(Lock)

    def chat(self, request: ChatRequest) -> ChatResponse:
        key = (request.runtime_user_id, request.session_id)
        # 同一会话按顺序处理，避免并发请求把两轮问答交叉写入历史。
        with self._locks[key]:
            messages = self._messages_by_session.setdefault(key, [])
            history_rounds = len(messages) // 2
            question = request.user_message
            intent = match_intent(question) or classify_intent_with_model(question)
            reply = compose_grounded_answer(question, messages, intent)

            # 模型失败时仍向用户展示备用回复，不让固定话术影响下一次对话。
            count = self._message_count_by_session.get(key, 0)
            if reply.used_model:
                messages.append({"role": "user", "content": question})
                messages.append({"role": "assistant", "content": reply.answer})
                del messages[:-6]
                count += 1
                self._message_count_by_session[key] = count

        summary = []
        if request.debug and request.reasoning_view != "off":
            summary = [
                f"本轮意图为 {intent.intent}，来源为 {intent.source}。",
                f"回答模型参考了最近 {history_rounds} 轮问答。"
                if reply.used_model
                else "未取得有效模型回复，使用备用话术。",
                "未查询业务数据，也未执行任何业务操作。",
            ]

        return ChatResponse(
            session_id=request.session_id,
            answer=reply.answer,
            intent=intent.intent,
            intent_result=intent,
            reasoning_summary=summary,
            session_state={
                "agent_version": AGENT_VERSION,
                "sentiment": reply.sentiment,
                "model_answer": reply.model_dump(),
                "llm_customer_boundary": {
                    "answer_source": "llm_only" if reply.used_model else "fallback",
                    "promotion_rules": "not_connected",
                    "order_logistics": "not_connected",
                    "refund_policy": "not_connected",
                    "business_tools": "not_connected",
                },
                "message_count": count,
                "runtime_context": {
                    "user_id": request.runtime_user_id,
                    "nickname": request.runtime_nickname,
                    "member_level": request.runtime_member_level,
                    "risk_level": request.runtime_risk_level,
                    "page_context": request.runtime_context or {},
                },
            },
        )
