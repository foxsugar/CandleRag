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
    DEFAULT_MODEL: str = "openai/deepseek-v3"

    # Embedding
    EMBEDDING_MODEL: str = "bge-m3"
    EMBEDDING_DIMENSION: int = 1024
    # 语义高亮（基于 bge-m3 句向量）相似度阈值：句向量与问题向量余弦相似度
    # 超过该阈值的句子将被高亮。范围 0~1，越大越严格。
    SEMANTIC_HIGHLIGHT_THRESHOLD: float = 0.5

    # Ollama
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    # ── Phase 5: RAG 评测（ragas）──
    # 评判模型：建议用非推理模型（如 qwen 系列）以降低延迟与成本，
    # 因为 deepseek-v3 等推理模型的思考链会干扰评分解析。
    EVAL_LLM_MODEL: str = "openai/qwen-turbo"
    EVAL_EMBEDDING_MODEL: str = "bge-m3"

    # LangFuse
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"
    # 是否使用 Celery 异步处理文档。若为 False（或运行环境无可用 worker），
    # 文档将在请求内同步处理，避免任务无人消费而永远停在 pending。
    CELERY_ENABLED: bool = True

    # Agent 配置
    AGENT_MAX_RETRIES: int = 2
    AGENT_DEFAULT_TOOLS: list[str] = ["retriever"]
    AGENT_ENABLE_WEB_SEARCH: bool = False
    AGENT_RECURSION_LIMIT: int = 20

    # ── Phase 3: 重排序器配置 ──
    # reranker 后端类型：
    #   "bailian" -> 调用阿里云百炼（DashScope）重排序 API（默认，无需本地 GPU）
    #   "local"   -> 本地 sentence-transformers CrossEncoder 模型
    RERANKER_TYPE: str = "bailian"
    # 百炼重排序模型名（gte-rerank-v2 / gte-rerank，按账号可用情况选择）
    RERANKER_MODEL: str = "gte-rerank-v2"
    # 本地 CrossEncoder 模型名（仅 RERANKER_TYPE=local 时使用）
    RERANKER_LOCAL_MODEL: str = "BAAI/bge-reranker-v2-m3"
    RERANKER_ENABLED: bool = True
    RERANKER_TOP_K: int = 10
    # 百炼/DashScope 配置：默认复用 LITELLM_API_KEY（百炼密钥）与网关地址
    BAILIAN_API_KEY: str = ""   # 为空时回退到 LITELLM_API_KEY
    BAILIAN_API_BASE: str = "https://dashscope.aliyuncs.com"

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

    # ── Phase 5: GraphRAG 知识图谱 ──
    GRAPHRAG_ENABLED: bool = True
    GRAPHRAG_DIR: str = ""   # 留空则使用 CHROMA_PERSIST_DIR/graphrag
    GRAPHRAG_HOPS: int = 2           # 图遍历最大跳数
    GRAPHRAG_TOP_K: int = 20         # 图召回最大分片数
    GRAPHRAG_BATCH_SIZE: int = 3     # 每次抽取合并的分片数

    # ── Phase 5: Adaptive RAG ──
    ADAPTIVE_ENABLED: bool = True    # 是否启用动态策略选择（Chat 接口默认开启）

    # ── Phase 5: Multi-Agent ──
    MULTI_AGENT_ENABLED: bool = True

    # ── Phase 5: A/B 测试 ──
    AB_TEST_ENABLED: bool = True

    # ── Phase 6: 复杂 PDF 混合解析（规则 / 本地 OCR / 多模态 VLM 三级路由）──
    # 是否启用混合解析（关闭则 PDF 仍走旧 pdfplumber 纯文本抽取）
    HYBRID_PDF_ENABLED: bool = True
    # 是否对复杂页调用多模态 VLM（默认关闭：需配置支持多模态的模型与 API Key）
    PDF_VLM_ENABLED: bool = False
    # 多模态模型（需经 LiteLLM 网关可达，如阿里云百炼的 qwen-vl-max）
    PDF_VLM_MODEL: str = "openai/qwen-vl-max"
    PDF_VLM_DPI: int = 150          # VLM 渲染分辨率（越高越准越贵）
    PDF_VLM_MAX_TOKENS: int = 2000
    # 路由阈值：超过则判为视觉复杂页 → 升级 VLM（无 VLM 时降级规则）
    PDF_COMPLEX_IMAGE_RATIO: float = 0.30   # 图片面积占比阈值
    PDF_COMPLEX_TABLE_LINES: int = 20       # 表格线数量阈值
    PDF_OCR_DPI: int = 200          # 扫描件 OCR 渲染分辨率
    # L0 规则解析后端：pdfplumber（默认，轻量）或 mineru（高质量端到端，需 pip install mineru）
    PDF_RULE_BACKEND: str = "pdfplumber"
    PDF_MINERU_TIMEOUT: int = 600   # MinerU 整文档解析超时（秒）

    # ── 用户记忆（Memory）──
    MEMORY_ENABLED: bool = True                 # 全局总开关（运维可关）
    MEMORY_LLM_MODEL: str = "openai/qwen-turbo" # 抽取用轻量模型（百炼 API）
    MEMORY_RECENT_TURNS: int = 6                # 抽取时回看的对话轮数
    MEMORY_INJECT_TOP_K: int = 10               # 注入 prompt 的记忆条数
    MEMORY_DEFAULT_IMPORTANCE: float = 0.5      # 新记忆默认重要度

    # ── 混合检索（向量 + BM25 稀疏 + 融合）──
    # 纯向量检索对专有名词、ID、代码片段、精确匹配类问题召回较差；
    # 混合检索叠加 BM25 稀疏召回并用 RRF/加权融合，显著提升这类查询的命中率。
    HYBRID_ENABLED: bool = True                 # 是否启用混合检索（关闭则回退纯向量）
    HYBRID_USE_RRF: bool = True                 # True=RRF 融合；False=加权融合（需归一化）
    HYBRID_VECTOR_WEIGHT: float = 0.6           # 加权融合时向量召回权重
    HYBRID_LEXICAL_WEIGHT: float = 0.4          # 加权融合时 BM25 召回权重
    HYBRID_RRF_K: int = 60                      # RRF 常数（默认 60）
    HYBRID_CANDIDATES_MULT: int = 2             # 向量/BM25 候选数 = k * 该倍数（供重排序）

    # ── P1-3: 真实 Web 搜索（打通 web 策略 / Corrective RAG 联网兜底）──
    # 后端类型：tavily（需 TAVILY_API_KEY）| searxng（需 SEARXNG_URL，自托管免费）
    WEB_SEARCH_ENABLED: bool = False
    WEB_SEARCH_PROVIDER: str = "tavily"
    TAVILY_API_KEY: str = ""
    SEARXNG_URL: str = "http://localhost:8080"
    WEB_SEARCH_MAX_RESULTS: int = 5

    # ── P1-4: Corrective RAG（检索置信度分级 + 拒答/联网护栏）──
    CORRECTIVE_ENABLED: bool = True
    CORRECTIVE_MIN_RERANK_SCORE: float = 0.05   # 置信度低于该值视为低质量检索
    CORRECTIVE_USE_LLM_GRADE: bool = True        # 是否用 LLM 对 top 文档做相关性评分

    # ── P1-5: 生成后忠实度（faithfulness）校验 ──
    FAITHFULNESS_ENABLED: bool = True
    FAITHFULNESS_MIN_SCORE: float = 0.5          # 低于该分视为不忠实，附警告

    # ── L2: 防提示词注入扫描（输入/输出过滤）──
    INJECTION_SCAN_ENABLED: bool = True          # 总开关
    INJECTION_SCAN_ACTION: str = "flag"          # flag=仅记录日志；block=拒绝请求
    INJECTION_SCAN_EXTRA_PATTERNS: list = []     # 额外正则 [{name, pattern}]，运维可扩展

    # ── P2-6: 语义缓存（相同/近似问题复用检索+生成结果）──
    SEMANTIC_CACHE_ENABLED: bool = True         # 关闭则每次都走完整检索+LLM
    SEMANTIC_CACHE_SIMILARITY: float = 0.96     # 余弦相似度 >= 该值视为命中缓存
    SEMANTIC_CACHE_TTL: int = 3600              # 缓存条目存活秒数（默认 1h）
    SEMANTIC_CACHE_MAX_ENTRIES: int = 500       # 进程内最大缓存条目（Redis 不在此限）
    SEMANTIC_CACHE_USE_REDIS: bool = True       # 是否用 Redis 做跨进程共享缓存

    # ── P2-7: 跨知识库全局检索 ──
    CROSS_KB_ENABLED: bool = True               # 是否允许一次查询搜多个知识库

    # ── P2-8: 对话级长期摘要记忆 ──
    CONV_SUMMARY_ENABLED: bool = True           # 将长对话压缩为摘要注入后续 prompt
    CONV_SUMMARY_MODEL: str = "openai/qwen-turbo"  # 摘要用轻量模型（省成本）
    CONV_SUMMARY_TRIGGER_ROUNDS: int = 4        # 每 N 轮对话后触发一次摘要更新
    CONV_SUMMARY_MAX_TOKENS: int = 800          # 摘要最大长度（token 估算）

    # ── P2-10: 更多 ingestion 来源（网页 URL 抓取）──
    URL_INGEST_ENABLED: bool = True
    URL_INGEST_TIMEOUT: float = 15.0            # 抓取超时（秒）
    URL_INGEST_MAX_CHARS: int = 200000          # 单页提取文本上限（约 200k 字符）

    # ── 雪花算法 ID 生成 ──
    # 多实例部署时，必须为每个节点分配不同的 worker_id / datacenter_id（0~31），
    # 否则同一毫秒内不同节点可能生成重复 ID。
    SNOWFLAKE_WORKER_ID: int = 1
    SNOWFLAKE_DATACENTER_ID: int = 1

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
