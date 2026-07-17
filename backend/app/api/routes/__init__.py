from fastapi import APIRouter

from app.api.routes.chat import router as chat_router
from app.api.routes.knowledge import router as knowledge_router
from app.api.routes.document import router as document_router
from app.api.routes.agent import router as agent_router
from app.api.routes.analytics import router as analytics_router
from app.api.routes.auth import router as auth_router
from app.api.routes.feedback import router as feedback_router
from app.api.routes.export import router as export_router
from app.api.routes.annotation import router as annotation_router
from app.api.routes.evaluation import router as evaluation_router
from app.api.routes.graphrag import router as graphrag_router
from app.api.routes.ab_test import router as ab_router
from app.api.routes.memory import router as memory_router

__all__ = [
    "chat_router",
    "knowledge_router",
    "document_router",
    "agent_router",
    "analytics_router",
    "auth_router",
    "feedback_router",
    "export_router",
    "annotation_router",
    "evaluation_router",
    "graphrag_router",
    "ab_router",
    "memory_router",
]
