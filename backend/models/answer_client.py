"""依据当前意图生成回复，保留分类模型已经识别出的情绪。"""

import os

from pydantic import BaseModel, Field, ValidationError

from backend.api.schemas import Intent, IntentResult, Sentiment
from backend.models.classifier_client import SENTIMENT_GUIDE
from llm_client import Message, call_chat_model, extract_assistant_message

CUSTOMER_PROMPT = (
    "你是小哲电商的 AI 客服。用简明、耐心的中文回应顾客。"
    "顾客的自述和历史回复都未经核实。不能查订单、物流、商品、活动规则或退款政策，"
    "不能承诺优惠、赔偿、退款或声称已经办理售后。需要时指引顾客到对应页面核实。"
    "意图只用来理解需求。沿用已知情绪，情绪未知时自行判断。"
    + SENTIMENT_GUIDE
    + "负面先表达理解，正面热情回应，中性直接说明。"
    "只返回 JSON 对象，包含非空字符串 answer 和顾客的 sentiment。"
)
FALLBACK: dict[Intent, str] = {
    "complaint": "很抱歉给您带来不便。请通过平台客服入口反馈具体问题，我无法代为提交投诉或确认赔偿。",
    "refund_request": "请在订单详情查看售后选项和退货条件，我无法核实退款资格或代为申请。",
    "order_query": "请在订单详情中查看配送进度，我暂时无法查询实时物流。",
    "promotion_consult": "请核对活动页和优惠券的适用条件，实际优惠以结算页为准。",
    "product_consult": "我无法核实具体商品参数。您可以先查看商品详情，或告诉我您最看重的功能。",
    "general_chat": "您好，有什么购物问题需要帮助吗？",
    "unknown": "能再说说您想咨询的商品或遇到的问题吗？",
}


class ModelReply(BaseModel):
    answer: str = Field(pattern=r"\S")
    sentiment: Sentiment


class GroundedAnswerResult(BaseModel):
    answer: str
    sentiment: Sentiment | None
    used_model: bool
    model_name: str | None
    fallback_reason: str | None = None


def compose_grounded_answer(
    question: str, history: list[Message], result: IntentResult
) -> GroundedAnswerResult:
    model = os.getenv("AGENT_OPENAI_MODEL", "").strip() or None
    # 只将枚举值放入系统消息，避免把分类器的自由文本当成指令。
    instructions = (
        f"{CUSTOMER_PROMPT}\n当前意图={result.intent}，已知情绪={result.sentiment or '未知'}。"
    )
    messages = [
        {"role": "system", "content": instructions},
        *history,
        {"role": "user", "content": question},
    ]
    try:
        text = extract_assistant_message(call_chat_model(messages, model=model))
        reply = ModelReply.model_validate_json(text)
    except (RuntimeError, ValidationError) as exc:
        return GroundedAnswerResult(
            answer=FALLBACK[result.intent],
            sentiment=result.sentiment,
            used_model=False,
            model_name=model,
            fallback_reason="invalid_model_reply"
            if isinstance(exc, ValidationError)
            else "model_unavailable",
        )
    return GroundedAnswerResult(
        answer=reply.answer.strip(),
        sentiment=result.sentiment or reply.sentiment,
        used_model=True,
        model_name=model,
    )
