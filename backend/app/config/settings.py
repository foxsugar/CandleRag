import os
from typing import List

from chromadb.config import Settings as ChromaSettings
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "RAG + Agent Backend"
    DEBUG: bool = True
    CORS_ORIGINS: List[str] = ["*"]

    # Database
    DATABASE_URL: str = "mysql+asyncmy://root:root@localhost:3306/rag_agent?charset=utf8mb4"

    # Chroma
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8000
    # CHROMA_PERSIST_DIR: str = "./chroma_data"
    CHROMA_PERSIST_DIR: str = "D:/PythonPackages"
    CHROMA_USE_HTTP: bool = False
    #PersistentClient 模式

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # MinIO
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "rag-documents"
    MINIO_USE_SSL: bool = False

    # LiteLLM
    LITELLM_API_KEY: str = "sk-ws-H.RYDRIHM.uhpI.MEQCIFF8GRYTEqguFWPns85mtbU5y9KaEpG3FpvpQp7fqiX0AiB3vMwLmpmRpK5ENZnmWMVYT9PEUlbHyn4YltiSCjDoRA"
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

    class Config:
        env_file = ".env"
        case_sensitive = True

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


settings = Settings()
