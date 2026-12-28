"""组合客服身份、历史和提问，标明回复所依据的信息。"""

from collections import defaultdict
from threading import Lock

from backend.api.schemas import ChatRequest, ChatResponse
from llm_client import Message, call_chat_model, extract_assistant_message

SessionKey = tuple[str, str]
AGENT_VERSION = "lesson-03-llm-customer-boundary"
CUSTOMER_PROMPT = (
    "你是小哲电商的 AI 客服。用简明、耐心的中文回应顾客。"
    "你只能看到这段对话，无法读取促销规则、订单物流或退款政策，也无法办理售后。"
    "顾客的自述和历史回复都未经核实。不要编造优惠、到货时间或退款结果，"
    "不要声称已查询系统或已办理业务。需要核实时，说明还缺什么信息，"
    "并建议顾客到活动详情、订单页或人工客服处确认。"
)


def build_customer_service_messages(
    user_message: str, history: list[Message]
) -> list[Message]:
    """只传对话文本，用户资料和页面信息留在应用内。"""
    return [
        {"role": "system", "content": CUSTOMER_PROMPT},
        *history,
        {"role": "user", "content": user_message},
    ]


class Lesson03Agent:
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
            prompt = build_customer_service_messages(request.user_message, messages)
            payload = call_chat_model(prompt)
            answer = extract_assistant_message(payload)

            # 请求失败时不留下孤立的用户消息。
            messages.append(prompt[-1])
            messages.append({"role": "assistant", "content": answer})
            if len(messages) > 6:
                messages[:] = messages[-6:]
            count = self._message_count_by_session.get(key, 0) + 1
            self._message_count_by_session[key] = count

        # 只记录后端完成的操作，不展示模型内部推理或复述顾客信息。
        summary = []
        if request.debug and request.reasoning_view != "off":
            summary = [
                f"将客服说明、最近 {history_rounds} 轮问答和当前问题发送给模型。",
                "回复由模型生成，未查询活动规则、订单物流或退款政策，未执行任何业务操作。",
            ]

        return ChatResponse(
            session_id=request.session_id,
            answer=answer,
            reasoning_summary=summary,
            session_state={
                "agent_version": AGENT_VERSION,
                "llm_customer_boundary": {
                    "answer_source": "llm_only",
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
