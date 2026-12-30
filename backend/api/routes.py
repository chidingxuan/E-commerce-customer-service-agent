"""第 04 课服务接口。"""

from fastapi import APIRouter

from backend.agents.customer_service_agent import AGENT_VERSION, Lesson04Agent
from backend.api.schemas import ChatRequest, ChatResponse


def create_router(agent: Lesson04Agent) -> APIRouter:
    router = APIRouter()

    @router.get("/health")
    def health():
        return {"status": "ok", "lesson": "04"}

    @router.get("/capabilities")
    def capabilities():
        return {
            "schema_version": "agent_capabilities_v1",
            "lesson": {"id": AGENT_VERSION, "number": 4, "title": "意图与情绪识别"},
            "endpoints": {"health": True, "chat": True},
            "features": {
                "chat": True,
                "runtime_context": True,
                "reasoning_summary": True,
                "reasoning_content": False,
                "structured_intent": True,
                "sentiment": True,
                "grounded_model_answer": True,
                "rag_citations": False,
                "tool_calls": False,
                "workflow": False,
                "memory": False,
            },
            "history_rounds": 3,
        }

    @router.post("/chat")
    def chat(request: ChatRequest) -> ChatResponse:
        return agent.chat(request)

    return router
