import logging
import sys
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.routes import (
    chat_router, knowledge_router, document_router, agent_router, analytics_router,
    auth_router, feedback_router, export_router, annotation_router, evaluation_router,
    graphrag_router, ab_router, memory_router,
)
from app.db.session import init_db, async_engine
from app.config.settings import settings

# ── 日志配置（在所有 import 之后、app 创建之前，确保 uvicorn 不会覆盖） ──
# uvicorn 启动时会检查 root logger 是否已有 handler，有则跳过自己的默认配置。
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)-30s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stdout,
    force=True,
)
logger = logging.getLogger(__name__)


async def _ensure_conversation_summary_column() -> None:
    """幂等补充 conversations.summary 列（兼容升级前的旧数据库）。"""
    try:
        from sqlalchemy import text
        from app.db.session import async_engine

        async with async_engine.begin() as conn:
            await conn.execute(
                text("ALTER TABLE conversations ADD COLUMN summary TEXT NULL")
            )
        logger.info("已补充 conversations.summary 列。")
    except Exception as e:
        # 列已存在（MySQL 1060 / 通用重复列）或表不存在时静默忽略
        if "Duplicate column" in str(e) or "1060" in str(e):
            logger.debug("conversations.summary 列已存在，跳过迁移。")
        else:
            logger.warning(f"补充 conversations.summary 列失败（可忽略）: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up...")
    await init_db()
    logger.info("Database tables created/verified.")
    # P2-8: 兼容已有库，幂等补充 conversations.summary 列（MySQL 重复列报错则忽略）
    await _ensure_conversation_summary_column()
    # 启动健康检查：embedding 客户端（Ollama / bge-m3）是否就绪
    try:
        from app.core.rag.embeddings import get_embedding_fn
        if get_embedding_fn() is None:
            logger.warning(
                "⚠️ Embedding client (Ollama/bge-m3) unavailable at startup. "
                "Retrieval & semantic highlight will be disabled until Ollama is reachable."
            )
        else:
            logger.info("✅ Embedding client (Ollama/bge-m3) ready.")
    except Exception as e:
        logger.warning(f"Startup embedding check skipped: {e}")
    yield
    logger.info("Shutting down...")
    await async_engine.dispose()
    logger.info("Database connections closed.")


app = FastAPI(
    title="RAG + Agent API",
    description="Backend API for RAG + Agent intelligent Q&A system",
    version="1.0.0",
    lifespan=lifespan,
)

# ── 请求日志中间件 ────────────────────────────────────────────
class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.time()
        response = await call_next(request)
        cost = time.time() - start
        logger.info(
            f"{request.method:7s} {request.url.path:40s} "
            f"{response.status_code}  ({cost:.3f}s)"
        )
        return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(RequestLoggingMiddleware)

# ── Phase 1-3 路由 ──
app.include_router(chat_router, prefix="/api/v1/chat", tags=["Chat"])
app.include_router(knowledge_router, prefix="/api/v1/knowledge", tags=["Knowledge"])
app.include_router(document_router, prefix="/api/v1", tags=["Documents"])
app.include_router(agent_router, prefix="/api/v1/agent", tags=["Agent"])
app.include_router(analytics_router, prefix="/api/v1/analytics", tags=["Analytics"])

# ── Phase 4 新路由 ──
app.include_router(auth_router, prefix="/api/v1/auth", tags=["Auth"])
app.include_router(feedback_router, prefix="/api/v1", tags=["Feedback"])
app.include_router(export_router, prefix="/api/v1", tags=["Export"])
app.include_router(annotation_router, prefix="/api/v1", tags=["Annotations"])
app.include_router(evaluation_router, prefix="/api/v1/evaluation", tags=["Evaluation"])

# ── Phase 5 新路由 ──
app.include_router(graphrag_router, prefix="/api/v1/graphrag", tags=["GraphRAG"])
app.include_router(ab_router, prefix="/api/v1/ab", tags=["A/B Test"])
app.include_router(memory_router, prefix="/api/v1/memory", tags=["Memory"])


@app.get("/api/v1/health")
async def health_check():
    status = {"status": "ok", "version": "1.0.0", "embedding": "unknown"}
    try:
        from app.core.rag.embeddings import get_embedding_fn
        status["embedding"] = "ready" if get_embedding_fn() is not None else "unavailable"
    except Exception:
        status["embedding"] = "error"
    return status


if __name__ == '__main__':
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,  # Debug 模式下必须关掉 reload，否则 uvicorn fork 子进程导致断点不生效
        log_level="info",
    )