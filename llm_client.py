"""电商客服的聊天模型接口。"""

import os
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"), interpolate=False)
SYSTEM = (
    "你是电商客服。用简短、友好的中文回答顾客。"
    "如果缺少订单、库存或活动规则，说明还要核实什么，不要承诺优惠、退款或到货时间。"
)
Message = dict[str, str]


def call_chat_model(messages: list[Message], *, model: str | None = None) -> dict[str, Any]:
    key = os.getenv("AGENT_OPENAI_API_KEY", "").strip()
    base = os.getenv("AGENT_OPENAI_BASE_URL", "").strip().rstrip("/")
    model = model or os.getenv("AGENT_OPENAI_MODEL", "").strip()
    if not all((key, base, model)):
        raise RuntimeError("请在 .env 或环境变量中填写模型地址、模型名和 API Key。")

    try:
        response = httpx.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "messages": messages},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"模型服务返回 HTTP {exc.response.status_code}。") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError("请求模型失败或响应格式有误。") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("模型响应应为 JSON 对象。")
    return payload


def extract_assistant_message(payload: dict[str, Any]) -> str:
    try:
        answer = payload["choices"][0]["message"]["content"]
    except (KeyError, TypeError, IndexError) as exc:
        raise RuntimeError("模型响应缺少回复内容。") from exc
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("模型返回了空回复。")
    return answer


def extract_token(model_response: dict[str, Any]) -> int | None:
    """部分服务不返回用量，缺失时不能把它当作零。"""
    usage = model_response.get("usage")
    if isinstance(usage, dict):
        token = usage.get("total_tokens")
        if type(token) is int and token >= 0:
            return token
    return None
