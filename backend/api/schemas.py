"""调试台与客服服务之间的请求和响应格式。"""

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, pattern=r"\S")
    runtime_user_id: str = Field(min_length=1, pattern=r"\S")
    user_message: str = Field(min_length=1, pattern=r"\S")
    runtime_nickname: str | None = None
    runtime_member_level: str | None = None
    runtime_risk_level: str | None = None
    runtime_context: dict[str, Any] | None = None
    reasoning_view: Literal["default", "off", "summary", "teaching"] = "default"
    debug: bool = True


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    reasoning_summary: list[str] = Field(description="后端公开的执行摘要")
    session_state: dict[str, Any]
