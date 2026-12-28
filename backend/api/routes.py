"""第 03 课服务接口。"""

from fastapi import APIRouter, HTTPException

from backend.agents.customer_service_agent import AGENT_VERSION, Lesson03Agent
from backend.api.schemas import ChatRequest, ChatResponse


def create_router(agent: Lesson03Agent) -> APIRouter:
    router = APIRouter()

    @router.get("/health")
    def health():
        return {"status": "ok", "lesson": "03"}

    @router.get("/capabilities")
    def capabilities():
        return {
            "schema_version": "agent_capabilities_v1",
            "lesson": {"id": AGENT_VERSION, "number": 3, "title": "客服回答的业务边界"},
            "endpoints": {"health": True, "chat": True},
            "features": {
                "chat": True,
                "runtime_context": True,
                "reasoning_summary": True,
                "reasoning_content": False,
                "structured_intent": False,
                "rag_citations": False,
                "tool_calls": False,
                "workflow": False,
                "memory": False,
            },
            "history_rounds": 3,
        }

    @router.post("/chat")
    def chat(request: ChatRequest) -> ChatResponse:
        try:
            return agent.chat(request)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return router
