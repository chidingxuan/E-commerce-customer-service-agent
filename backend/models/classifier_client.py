"""分类模型只读取当前问题，分类来源和命中词由程序填写。"""

import os
from typing import get_args

from pydantic import ValidationError

from backend.api.schemas import Classification, Intent, IntentResult
from llm_client import call_chat_model, extract_assistant_message

SENTIMENT_GUIDE = (
    "根据顾客实际用词判断情绪。满意或赞扬用 positive，愤怒或失望用 negative，"
    "一般咨询或情绪不明确用 neutral。退货、退款和查物流本身不代表不满。"
)
CLASSIFIER_PROMPT = (
    "只对顾客当前这句话分类，不回答问题。输出一个 JSON 对象，"
    "包含 intent、sentiment、confidence（0 到 1 的数字）和 explanation（一句简短依据）。"
    f"intent 只能选 {', '.join(get_args(Intent))}。注意否定表达，不能确定时用 unknown。"
    + SENTIMENT_GUIDE
)


def classify_intent_with_model(question: str) -> IntentResult:
    messages = [
        {"role": "system", "content": CLASSIFIER_PROMPT},
        {"role": "user", "content": question},
    ]
    try:
        model = os.getenv("AGENT_CLASSIFIER_MODEL", "").strip()
        content = extract_assistant_message(call_chat_model(messages, model=model)).strip()
        # 兼容部分服务在 JSON 外面添加的 Markdown 代码块。
        if content.startswith("```") and content.endswith("```"):
            content = "\n".join(content.splitlines()[1:-1])
        prediction = Classification.model_validate_json(content)
    except (RuntimeError, ValidationError):
        return IntentResult(
            intent="unknown",
            source="rules_fallback",
            confidence=0.3,
            explanation="缺少明确的规则依据，分类服务也未返回有效结果。",
        )
    return IntentResult(source="classifier", **prediction.model_dump())
