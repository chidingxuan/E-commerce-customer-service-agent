"""只用当前消息中的明确诉求分流，含糊或互相冲突的表达留给分类器。"""

import re

from backend.api.schemas import Intent, IntentResult

KEYWORDS: dict[Intent, tuple[str, ...]] = {
    "complaint": ("投诉", "举报", "曝光", "赔偿", "315", "别踢皮球"),
    "refund_request": ("退款", "退货", "退钱", "取消订单", "质量问题", "坏了", "无法开机"),
    "order_query": ("物流", "快递", "发货", "运单", "到哪", "查订单"),
    "promotion_consult": ("优惠", "活动", "折扣", "满减", "会员价", "券"),
    "product_consult": ("推荐", "哪个好", "怎么选", "哪款好"),
    "general_chat": ("在吗", "您好", "你好", "谢谢"),
}
NEGATED = re.compile(
    r"(?:不是|并非|不想|不打算|不需要|无需|不用|不要|不|没说要)(?:想要|想|要|申请|办理|再){0,2}$"
)
REFUND_GOAL = re.compile(
    r"(?:帮我|申请|我要|我想|直接|立刻|办理|能否|能不能|可以|马上|赶紧|是否|还能)[^，。？！,!?]{0,6}(?:退货|退款|退钱|取消订单)"
)


def match_intent(message: str) -> IntentResult | None:
    hits: dict[Intent, list[str]] = {}
    for intent, words in KEYWORDS.items():
        for word in words:
            for match in re.finditer(re.escape(word), message):
                if NEGATED.search(message[: match.start()].rstrip()):
                    return None
                matched = hits.setdefault(intent, [])
                if word not in matched:
                    matched.append(word)

    # 问候本身不能覆盖其余没有识别出的诉求。
    if "general_chat" in hits and not re.fullmatch(
        r"(?:你好|您好|在吗|谢谢|[，。！？,.!?\s])+", message
    ):
        del hits["general_chat"]
    if "complaint" in hits:
        selected = "complaint"
    elif "refund_request" in hits and REFUND_GOAL.search(message):
        selected = "refund_request"
    elif len(hits) == 1:
        selected = next(iter(hits))
    else:
        return None

    return IntentResult(
        intent=selected,
        source="rules",
        confidence=0.95,
        matched_keywords=hits[selected],
        explanation="命中明确诉求：" + "、".join(hits[selected]),
    )
