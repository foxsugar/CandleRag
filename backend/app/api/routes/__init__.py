from fastapi import APIRouter

from app.api.routes.chat import router as chat_router
from app.api.routes.knowledge import router as knowledge_router
from app.api.routes.document import router as document_router
from app.api.routes.agent import router as agent_router
from app.api.routes.analytics import router as analytics_router

__all__ = [
    "chat_router",
    "knowledge_router",
    "document_router",
    "agent_router",
    "analytics_router",
]
