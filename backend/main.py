"""从仓库根目录运行 python -m uvicorn backend.main:app。"""

from fastapi import FastAPI

from backend.agents.customer_service_agent import Lesson04Agent
from backend.api.routes import create_router


def create_app() -> FastAPI:
    app = FastAPI(title="电商客服 Agent")
    app.include_router(create_router(Lesson04Agent()))
    return app


app = create_app()
