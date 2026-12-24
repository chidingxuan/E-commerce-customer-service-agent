"""第 02 课服务接口。"""

from fastapi import APIRouter, HTTPException

from backend.agents.customer_service_agent import Lesson02Agent
from backend.api.schemas import ChatRequest, ChatResponse


def create_router(agent: Lesson02Agent) -> APIRouter:
    router = APIRouter()

    @router.get("/health")
    def health():
        return {"status": "ok", "lesson": "02"}

    @router.get("/capabilities")
    def capabilities():
        return {
            "schema_version": "agent_capabilities_v1",
            "lesson": {"id": "lesson-02-chat-service", "number": 2, "title": "对话服务"},
            "endpoints": {"health": True, "chat": True},
            "features": {"chat": True, "runtime_context": True, "memory": False},
            "history_rounds": 3,
        }

    @router.post("/chat")
    def chat(request: ChatRequest) -> ChatResponse:
        try:
            return agent.chat(request)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return router
