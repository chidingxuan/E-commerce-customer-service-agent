"""按用户和会话保存最近三轮成功的对话。"""

from collections import defaultdict
from threading import Lock

from backend.api.schemas import ChatRequest, ChatResponse
from llm_client import SYSTEM, Message, call_chat_model, extract_assistant_message

SessionKey = tuple[str, str]


class Lesson02Agent:
    def __init__(self) -> None:
        self._messages_by_session: dict[SessionKey, list[Message]] = {}
        self._message_count_by_session: dict[SessionKey, int] = {}
        self._locks = defaultdict(Lock)

    def chat(self, request: ChatRequest) -> ChatResponse:
        key = (request.runtime_user_id, request.session_id)
        # 同一会话按顺序处理，避免并发请求把两轮问答交叉写入历史。
        with self._locks[key]:
            messages = self._messages_by_session.setdefault(key, [])
            turn = {"role": "user", "content": request.user_message}
            payload = call_chat_model([
                {"role": "system", "content": SYSTEM},
                *messages,
                turn,
            ])
            answer = extract_assistant_message(payload)

            # 请求失败时不留下孤立的用户消息。
            messages.append(turn)
            messages.append({"role": "assistant", "content": answer})
            if len(messages) > 6:
                messages[:] = messages[-6:]
            count = self._message_count_by_session.get(key, 0) + 1
            self._message_count_by_session[key] = count

        return ChatResponse(
            session_id=request.session_id,
            answer=answer,
            session_state={
                "agent_version": "lesson-02-chat-service",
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
