import os
from pathlib import Path
from typing import List

from chromadb.config import Settings as ChromaSettings
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        # 同时搜索项目根目录和 backend/ 子目录的 .env
        extra="ignore",
    )

    APP_NAME: str = "RAG + Agent Backend"
    DEBUG: bool = True
    CORS_ORIGINS: List[str] = ["*"]

    # Database
    DATABASE_URL: str = "mysql+asyncmy://root:root@localhost:3306/rag_agent?charset=utf8mb4"

    # Chroma
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8000
    CHROMA_PERSIST_DIR: str = "D:/PythonPackages"
    CHROMA_USE_HTTP: bool = False

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # MinIO
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "rag-documents"
    MINIO_USE_SSL: bool = False

    # LiteLLM
    LITELLM_API_KEY: str = ""
    LITELLM_API_BASE: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    DEFAULT_MODEL: str = "openai/deepseek-r1"

    # Embedding
    EMBEDDING_MODEL: str = "bge-m3"
    EMBEDDING_DIMENSION: int = 1024

    # Ollama
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    # LangFuse
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # Agent 配置
    AGENT_MAX_RETRIES: int = 2
    AGENT_DEFAULT_TOOLS: list[str] = ["retriever"]
    AGENT_ENABLE_WEB_SEARCH: bool = False
    AGENT_RECURSION_LIMIT: int = 20

    # ── Phase 3: 重排序器配置 ──
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"
    RERANKER_ENABLED: bool = True
    RERANKER_TOP_K: int = 10

    # ── Phase 3: 上下文压缩 ──
    CONTEXT_MAX_TOKENS: int = 3000
    CONTEXT_SLIDING_WINDOW_SIZE: int = 300
    CONTEXT_SLIDING_WINDOW_STRIDE: int = 150

    # ── Phase 3: 多轮对话 ──
    HISTORY_MAX_ROUNDS: int = 4
    HISTORY_MAX_TOKENS: int = 1000

    # ── Phase 3: OCR ──
    OCR_ENABLED: bool = True
    OCR_LANG: str = "chi_sim+eng"
    IMAGE_EXTENSIONS: List[str] = ["png", "jpg", "jpeg", "webp", "bmp"]

    # ── Phase 4: 用户认证 ──
    SECRET_KEY: str = "rag-agent-secret-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_HOURS: int = 24
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ── Phase 4: 文档导出 ──
    EXPORT_TEMP_DIR: str = "D:/rag_exports"
    EXPORT_MAX_CHUNKS: int = 500

    # ── Phase 4: 性能优化 ──
    CACHE_ENABLED: bool = True
    CACHE_TTL_SECONDS: int = 300
    ANALYTICS_CACHE_TTL: int = 60

    def get_chroma_settings(self) -> ChromaSettings:
        if self.CHROMA_USE_HTTP:
            return ChromaSettings(
                chroma_server_host=self.CHROMA_HOST,
                chroma_server_http_port=str(self.CHROMA_PORT),
                chroma_server_cors_allow_origins=["*"],
            )
        return ChromaSettings(
            persist_directory=self.CHROMA_PERSIST_DIR,
            anonymized_telemetry=False,
        )


# ── 手动加载 .env 到环境变量（确保在 Settings() 实例化之前注入） ──
_env_paths = [
    Path.cwd() / ".env",
    Path(__file__).resolve().parent.parent.parent.parent / ".env",   # 项目根目录 d:/project/rag_learn/.env
    Path(__file__).resolve().parent.parent / ".env",                 # backend/.env
]
for _p in _env_paths:
    if _p.exists():
        with open(_p, encoding="utf-8") as _f:
            for _line in _f:
                _line = _line.strip()
                if not _line or _line.startswith("#") or "=" not in _line:
                    continue
                _key, _val = _line.split("=", 1)
                _key = _key.strip()
                _val = _val.strip()
                # 仅在未设置时注入
                if _key not in os.environ:
                    os.environ[_key] = _val
        break

settings = Settings()

# 确保 LLM API Key 同时注入为 OPENAI_API_KEY，供 LiteLLM / OpenAI 底层客户端使用
if settings.LITELLM_API_KEY and "OPENAI_API_KEY" not in os.environ:
    os.environ["OPENAI_API_KEY"] = settings.LITELLM_API_KEY
if settings.LITELLM_API_BASE and "OPENAI_BASE_URL" not in os.environ:
    os.environ["OPENAI_BASE_URL"] = settings.LITELLM_API_BASE
