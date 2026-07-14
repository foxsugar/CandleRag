# RAG + Agent 智能问答系统 — 项目设计文档

> **向量数据库**: Chroma（开发/试用阶段）
> **元数据库**: MySQL 8.0+
> **更新时间**: 2026-06-29

---

## 目录

1. [项目概述](#1-项目概述)
2. [技术栈](#2-技术栈)
3. [整体架构](#3-整体架构)
4. [前端架构](#4-前端架构)
5. [后端架构](#5-后端架构)
6. [数据模型设计](#6-数据模型设计)
7. [向量数据库（Chroma）集成](#7-向量数据库chroma集成)
8. [Agent 工作流设计](#8-agent-工作流设计)
9. [API 接口设计](#9-api-接口设计)
10. [部署方案](#10-部署方案)
11. [迭代路线图](#11-迭代路线图)

---

## 1. 项目概述

### 1.1 项目目标

构建一个融合 **RAG（检索增强生成）** 与 **Agent（智能代理）** 的企业级智能问答系统：

- **RAG 能力**：基于私有知识库进行精准检索，结合大模型生成可信回答
- **Agent 能力**：自主规划、多步推理、工具调用、自我反思
- **多轮对话**：维护对话上下文，支持追问与澄清
- **知识管理**：文档上传、自动切片、向量化索引
- **可观测性**：全链路追踪、成本监控、质量评估

### 1.2 核心流程图

```
用户输入
    │
    ▼
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│  Query      │────▶│   Agent      │────▶│   工具执行    │
│  理解/改写   │     │   工作流     │     │  (检索/计算)  │
└─────────────┘     └──────────────┘     └──────────────┘
                           │
                           ▼
                    ┌──────────────┐
                    │  生成回答    │
                    │  + 引用标注   │
                    └──────────────┘
                           │
                           ▼
                    ┌──────────────┐
                    │  质量评估    │
                    │  (是否需要重试)│
                    └──────────────┘
```

---

## 2. 技术栈

### 2.1 前端

| 技术 | 版本 | 用途 |
|------|------|------|
| Vue 3 | ^3.5 | UI 框架 |
| Nuxt 3 | ^3.14 | SSR / 全栈框架 |
| Element Plus | ^2.9 | 组件库 |
| UnoCSS | ^0.65 | 原子化 CSS |
| Pinia | ^2.3 | 状态管理 |
| TypeScript | ^5.6 | 类型安全 |
| Vite | ^6.0 | 构建工具 |
| marked | ^14 | Markdown 渲染 |
| highlight.js | ^11 | 代码高亮 |
| echarts | ^5.6 | 图表（分析页） |

### 2.2 后端

| 技术 | 版本 | 用途 |
|------|------|------|
| Python | >=3.11 | 运行时 |
| FastAPI | ^0.115 | API 框架 |
| LangChain | ^0.3 | RAG 编排 |
| LangGraph | ^0.2 | Agent 图工作流 |
| LangChain-Chroma | — | Chroma 向量存储集成 |
| LiteLLM | ^1.50 | 统一 LLM 接口 |
| SQLAlchemy | ^2.0 | ORM |
| aiomysql | ^0.2 | MySQL 异步驱动 |
| Celery | ^5.4 | 异步任务队列 |
| Redis | ^7 | 消息代理 + 缓存 |
| MinIO | — | 对象存储（文档文件） |
| LangFuse | ^2.60 | LLM 可观测性 |

### 2.3 数据库与中间件

| 组件 | 用途 | 部署方式 |
|------|------|----------|
| MySQL 8.0+ | 元数据存储（知识库、文档、对话、消息） | Docker 或云服务 |
| Chroma | 向量数据库（嵌入索引与检索） | Docker 或 Embedding |
| Redis 7 | Celery Broker + Cache | Docker |
| MinIO | 文件存储（原始文档、切片文本） | Docker |

### 2.4 为什么选择 Chroma（试用阶段）

| 对比项 | Chroma | Milvus |
|--------|--------|--------|
| 部署复杂度 | 极简（pip install 即可运行 / Docker 单容器） | 复杂（依赖 etcd、coordinator 等多组件） |
| 开发/试用 | 非常适合原型验证、个人项目和小团队试用 | 更适合大规模生产环境 |
| 扩展性 | 中等（单机百万级向量） | 优秀（分布式十亿级） |
| 检索性能 | 小规模数据优秀 | 大规模数据卓越 |
| 社区活跃度 | 快速增长 | 成熟稳定 |

> **试用评估标准**: 在项目早期阶段（<100万向量），Chroma 完全满足需求。当数据量增长后可平滑迁移至 Milvus，接口层面通过 LangChain VectorStore 抽象屏蔽差异。

---

## 3. 整体架构

```
┌──────────────────────────────────────────────────────────────────┐
│                        客户端 (Browser)                           │
│              Nuxt 3 + Element Plus + UnoCSS                      │
└─────────────────────────┬────────────────────────────────────────┘
                          │ HTTP / SSE
                          ▼
┌──────────────────────────────────────────────────────────────────┐
│                    Nginx (反向代理)                                │
│                   /api  → backend:8000                           │
│                   /     → frontend:3000                          │
└─────────────────────────┬────────────────────────────────────────┘
                          │
                          ▼
┌──────────────────────────────────────────────────────────────────┐
│                   FastAPI Backend (uvicorn)                       │
│                                                                   │
│  ┌─────────────┐  ┌──────────────┐  ┌────────────────────────┐   │
│  │  API Routes  │  │  LangGraph   │  │    Service Layer       │   │
│  │  (SSE Stream) │  │  Agent Graph  │  │  (RAG / Document)     │   │
│  └─────────────┘  └──────────────┘  └────────────────────────┘   │
└───────┬─────────────────────┬─────────────────────┬───────────────┘
        │                     │                     │
        ▼                     ▼                     ▼
┌──────────────┐  ┌──────────────────┐  ┌────────────────────┐
│   MySQL 8.0  │  │  Chroma (向量)    │  │      Celery        │
│  (元数据)     │  │  (嵌入索引)       │  │  (文档处理 Worker)  │
└──────────────┘  └──────────────────┘  └────────┬───────────┘
                                                 │
                                                 ▼
                                        ┌────────────────────┐
                                        │      MinIO         │
                                        │  (文件存储)         │
                                        └────────────────────┘
```

### 3.1 分层说明

| 层级 | 职责 |
|------|------|
| **展示层** | Vue 3 组件、SSR 渲染、SSE 流式展示、交互管理 |
| **接入层** | Nginx 反向代理、API 路由、认证鉴权、限流 |
| **编排层** | LangGraph Agent 工作流（路由/规划/推理/检索/生成/评估） |
| **服务层** | RAG Pipeline、文档处理、知识库管理、对话管理 |
| **数据层** | MySQL（结构化元数据）、Chroma（向量索引）、MinIO（文件） |
| **任务层** | Celery 异步处理文档解析、切片、嵌入 |

---

## 4. 前端架构

### 4.1 目录结构

```
frontend/                       # Vue 3 + Vite 纯前端 SPA（无 SSR）
├── index.html                   # 入口 HTML
├── vite.config.ts               # Vite 配置（含 /api 代理）
├── nginx.conf                   # 静态托管 + API 反向代理
├── package.json
├── tsconfig.json
├── src/
│   ├── main.ts                  # 应用入口
│   ├── App.vue                  # 根组件（布局 + router-view）
│   ├── router/                  # 前端路由
│   ├── views/                   # 页面视图（chat / knowledge / analytics / agent / settings / auth）
│   ├── components/              # 组件（layout / chat / ui）
│   ├── composables/             # 组合式函数（含 SSE 流式）
│   ├── stores/                  # Pinia 状态
│   ├── api/                     # API 客户端
│   └── styles/                  # 设计系统
├── components/
│   ├── layout/
│   │   ├── AppSidebar.vue       # 侧边栏导航
│   │   └── AppHeader.vue        # 顶部栏
│   ├── chat/
│   │   ├── ChatWindow.vue       # 聊天窗口容器
│   │   ├── MessageBubble.vue    # 消息气泡（支持 Markdown + 引用）
│   │   ├── ChatInput.vue        # 输入框（支持 @ 工具、文件上传）
│   │   ├── CitationCard.vue     # 引用来源卡片
│   │   └── AgentThought.vue     # Agent 思考过程展示
│   ├── knowledge/
│   │   ├── KnowledgeTable.vue       # 知识库列表表格
│   │   ├── KnowledgeCreateDialog.vue # 创建知识库对话框
│   │   ├── DocumentList.vue         # 文档列表
│   │   └── DocumentUploader.vue     # 文档上传组件
│   └── common/
│       ├── MarkdownRenderer.vue # Markdown 渲染组件
│       └── LoadingOverlay.vue   # 加载遮罩
├── composables/
│   ├── useChat.ts               # 聊天逻辑（SSE 订阅、消息管理）
│   ├── useKnowledge.ts          # 知识库 CRUD
│   ├── useSSE.ts                # SSE 流式连接封装
│   └── useAuth.ts               # 认证（预留）
├── stores/
│   ├── chatStore.ts             # 聊天状态（Pinia）
│   └── knowledgeStore.ts        # 知识库状态
├── plugins/
│   ├── element-plus.ts          # Element Plus 按需导入
│   └── marked.ts                # Markdown 渲染插件
├── types/
│   ├── chat.ts                  # 聊天相关类型
│   ├── knowledge.ts             # 知识库相关类型
│   └── api.ts                   # API 响应类型
└── public/
    └── favicon.ico
```

### 4.2 核心交互流程

```
用户输入问题
    │
    ▼
ChatInput.vue ──→ useChat().sendMessage()
    │
    ▼
POST /api/v1/chat/completions  (SSE)
    │
    ▼
useSSE.ts 逐块解析 SSE 事件流
    │
    ├── 事件: "thinking"  ──→ AgentThought.vue 展示推理过程
    ├── 事件: "tool_call" ──→ 展示工具调用信息
    ├── 事件: "chunk"     ──→ MessageBubble.vue 增量渲染文本
    └── 事件: "done"      ──→ CitationCard.vue 展示引用来源
```

---

## 5. 后端架构

### 5.1 目录结构

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI 应用入口
│   ├── api/
│   │   ├── __init__.py
│   │   ├── deps.py                 # 依赖注入（DB 会话等）
│   │   └── routes/
│   │       ├── __init__.py
│   │       ├── chat.py             # 聊天 API（SSE 流式）
│   │       ├── knowledge.py        # 知识库 CRUD API
│   │       ├── document.py         # 文档上传/管理 API
│   │       ├── agent.py            # Agent 配置/日志 API
│   │       └── analytics.py        # 数据分析 API
│   ├── core/
│   │   ├── __init__.py
│   │   ├── agent/
│   │   │   ├── __init__.py
│   │   │   ├── graph.py            # LangGraph 图定义
│   │   │   ├── state.py            # Agent 状态定义
│   │   │   ├── nodes.py            # 各节点逻辑（router/retriever/grader/generator...）
│   │   │   └── tools.py            # 自定义工具定义
│   │   └── rag/
│   │       ├── __init__.py
│   │       ├── pipeline.py         # RAG 主流程编排
│   │       ├── retriever.py        # Chroma 检索器封装
│   │       ├── reranker.py         # 重排序器
│   │       ├── context_builder.py  # 上下文构建（切片合并/窗口扩展）
│   │       └── query_rewriter.py   # 查询改写（多轮/复杂查询）
│   ├── db/
│   │   ├── __init__.py
│   │   ├── session.py              # MySQL 异步会话管理
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── base.py             # 基类（UUID、时间戳）
│   │   │   ├── knowledge.py        # 知识库模型
│   │   │   ├── document.py         # 文档模型
│   │   │   ├── conversation.py     # 对话模型
│   │   │   ├── message.py          # 消息模型
│   │   │   └── agent_config.py     # Agent 配置模型
│   │   └── vector_store.py         # Chroma 向量存储管理
│   ├── config/
│   │   ├── __init__.py
│   │   └── settings.py             # 配置管理（pydantic-settings）
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── chat.py                 # 聊天请求/响应 schema
│   │   ├── knowledge.py            # 知识库 schema
│   │   └── document.py             # 文档 schema
│   ├── services/
│   │   ├── __init__.py
│   │   ├── knowledge_service.py    # 知识库业务逻辑
│   │   ├── document_service.py     # 文档处理业务逻辑
│   │   └── conversation_service.py # 对话业务逻辑
│   └── tasks/
│       ├── __init__.py
│       ├── celery_app.py           # Celery 应用定义
│       └── document_tasks.py       # 文档处理任务（解析→切片→嵌入）
├── alembic/                        # 数据库迁移
│   ├── env.py
│   └── versions/
├── alembic.ini
├── requirements.txt
├── Dockerfile
└── .env.example
```

### 5.2 后端核心模块职责

| 模块 | 职责 |
|------|------|
| `api/routes/chat.py` | SSE 流式聊天接口，Agent 工作流入口 |
| `api/routes/knowledge.py` | 知识库 CRUD |
| `api/routes/document.py` | 文档上传、状态管理 |
| `core/agent/graph.py` | LangGraph 图定义，编排 Agent 节点 |
| `core/agent/nodes.py` | 各节点实现（路由、检索、评分、生成等） |
| `core/rag/retriever.py` | Chroma 向量检索封装 |
| `core/rag/reranker.py` | 交叉编码器重排序（提升精度） |
| `db/vector_store.py` | Chroma 客户端管理与集合操作 |
| `tasks/document_tasks.py` | Celery 异步处理文档 |

---

## 6. 数据模型设计

### 6.1 MySQL 表结构

#### 6.1.1 知识库表 (`knowledge_bases`)

```sql
CREATE TABLE knowledge_bases (
    id VARCHAR(36) NOT NULL PRIMARY KEY,       -- UUID
    name VARCHAR(200) NOT NULL,                -- 知识库名称
    description TEXT,                          -- 描述
    embedding_model VARCHAR(100) NOT NULL DEFAULT 'BAAI/bge-large-zh-v1.5',  -- 嵌入模型
    chunk_strategy JSON,                       -- 切片策略（chunk_size, overlap, separators）
    chroma_collection VARCHAR(200) NOT NULL,   -- 对应的 Chroma 集合名称
    vector_dimension INT NOT NULL DEFAULT 1024, -- 向量维度
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_chroma_collection (chroma_collection),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

#### 6.1.2 文档表 (`documents`)

```sql
CREATE TABLE documents (
    id VARCHAR(36) NOT NULL PRIMARY KEY,       -- UUID
    kb_id VARCHAR(36) NOT NULL,                -- 所属知识库 ID
    filename VARCHAR(255) NOT NULL,            -- 原始文件名
    file_type VARCHAR(50) NOT NULL,            -- 文件类型（pdf, docx, md, txt, csv）
    file_size BIGINT NOT NULL DEFAULT 0,       -- 文件大小（字节）
    file_path VARCHAR(500),                    -- MinIO 存储路径
    status ENUM('pending','processing','indexed','failed') NOT NULL DEFAULT 'pending',
    error_message TEXT,                        -- 错误信息
    chunk_count INT NOT NULL DEFAULT 0,        -- 切片数量
    page_count INT DEFAULT 0,                  -- 页数（PDF）
    metadata JSON,                             -- 额外元数据
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_kb_id (kb_id),
    INDEX idx_status (status),
    INDEX idx_kb_status (kb_id, status),
    FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

#### 6.1.3 文档切片表 (`document_chunks`)

```sql
CREATE TABLE document_chunks (
    id VARCHAR(36) NOT NULL PRIMARY KEY,       -- UUID
    document_id VARCHAR(36) NOT NULL,           -- 所属文档 ID
    kb_id VARCHAR(36) NOT NULL,                -- 知识库 ID（方便关联查询）
    chunk_index INT NOT NULL,                  -- 切片序号
    content LONGTEXT NOT NULL,                 -- 切片文本内容
    char_count INT NOT NULL DEFAULT 0,         -- 字符数
    chroma_id VARCHAR(255),                    -- Chroma 中的向量 ID
    metadata JSON,                             -- 页面号/标题/摘要等元数据
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_document_id (document_id),
    INDEX idx_kb_id (kb_id),
    INDEX idx_chroma_id (chroma_id),
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
    FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

#### 6.1.4 对话表 (`conversations`)

```sql
CREATE TABLE conversations (
    id VARCHAR(36) NOT NULL PRIMARY KEY,       -- UUID
    title VARCHAR(200) NOT NULL DEFAULT '新对话', -- 对话标题
    kb_id VARCHAR(36),                         -- 关联知识库（可选）
    agent_config JSON,                         -- Agent 配置（温度/模型/工具列表等）
    message_count INT NOT NULL DEFAULT 0,
    token_count INT NOT NULL DEFAULT 0,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_kb_id (kb_id),
    INDEX idx_updated_at (updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

#### 6.1.5 消息表 (`messages`)

```sql
CREATE TABLE messages (
    id VARCHAR(36) NOT NULL PRIMARY KEY,       -- UUID
    conversation_id VARCHAR(36) NOT NULL,       -- 所属对话 ID
    role ENUM('user','assistant','system','tool') NOT NULL,
    content LONGTEXT,                          -- 消息内容
    agent_trace JSON,                          -- Agent 推理过程（思考链/工具调用等）
    citations JSON,                            -- 引用来源列表
    tokens_input INT DEFAULT 0,
    tokens_output INT DEFAULT 0,
    latency_ms INT DEFAULT 0,                  -- 响应耗时
    model_name VARCHAR(100),                   -- 使用的模型
    metadata JSON,                             -- 额外元数据
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_conversation_id (conversation_id),
    INDEX idx_created_at (created_at),
    FULLTEXT INDEX ft_content (content),       -- 全文搜索
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

### 6.2 实体关系图

```
knowledge_bases  1 ──── N  documents
knowledge_bases  1 ──── 1  chroma_collection (Chroma)
documents        1 ──── N  document_chunks
document_chunks  1 ──── 1  chroma_document (Chroma)
conversations    1 ──── N  messages
conversations   N ──── 1  knowledge_bases (可选关联)
```

---

## 7. 向量数据库（Chroma）集成

### 7.1 为什么在试用阶段选择 Chroma

| 因素 | Chroma | 说明 |
|------|--------|------|
| **安装** | `pip install chromadb` | 零依赖，可内嵌运行 |
| **启动** | `chroma run` 或嵌入模式 | 无需 Docker 即可开发 |
| **API** | LangChain Chroma VectorStore | 标准接口，迁移成本低 |
| **数据持久化** | 本地磁盘持久化 | 生产可挂载卷 |
| **集合管理** | 每个知识库对应一个 Collection | 天然隔离 |
| **元数据过滤** | `where` 过滤器 | 支持文档级过滤 |
| **距离算法** | L2 / Cosine / IP | 可按需配置 |

### 7.2 Chroma 集成示意

```python
# backend/app/db/vector_store.py
import chromadb
from chromadb.config import Settings
from app.config.settings import settings

class VectorStoreManager:
    """Chroma 向量存储管理器"""

    def __init__(self):
        self.client = chromadb.HttpClient(
            host=settings.CHROMA_HOST,
            port=settings.CHROMA_PORT,
        ) if settings.CHROMA_USE_HTTP else chromadb.PersistentClient(
            path=settings.CHROMA_PERSIST_DIR
        )

    def get_or_create_collection(self, collection_name: str, dimension: int = 1024):
        """获取或创建集合（每个知识库一个集合）"""
        return self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine", "dimension": dimension}
        )

    def add_documents(
        self,
        collection_name: str,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict],
    ):
        collection = self.client.get_collection(collection_name)
        collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def similarity_search(
        self,
        collection_name: str,
        query_embedding: list[float],
        k: int = 10,
        where: dict | None = None,
    ) -> list[dict]:
        collection = self.client.get_collection(collection_name)
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=k,
            where=where,
        )
        return [
            {
                "id": id_,
                "document": doc,
                "metadata": meta,
                "distance": dist,
            }
            for id_, doc, meta, dist in zip(
                results["ids"][0],
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            )
        ]

    def delete_collection(self, collection_name: str):
        """删除集合（删除知识库时调用）"""
        try:
            self.client.delete_collection(collection_name)
        except ValueError:
            pass  # 集合不存在时忽略
```

### 7.3 LangChain Chroma 集成

```python
# backend/app/core/rag/retriever.py
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings
from app.config.settings import settings

class ChromaRetriever:
    """基于 LangChain Chroma 封装的检索器"""

    def __init__(self, embedding_function: Embeddings):
        self.embedding_function = embedding_function

    def get_retriever(
        self,
        collection_name: str,
        k: int = 10,
        score_threshold: float = 0.0,
        search_type: str = "similarity",
        filter: dict | None = None,
    ):
        vector_store = Chroma(
            collection_name=collection_name,
            embedding_function=self.embedding_function,
            persist_directory=settings.CHROMA_PERSIST_DIR,
            client_settings=settings.get_chroma_settings(),
        )
        return vector_store.as_retriever(
            search_type=search_type,
            search_kwargs={
                "k": k,
                "score_threshold": score_threshold,
                "filter": filter,
            },
        )
```

### 7.4 Chroma 数据隔离策略

```
Chroma Root
├── collection: kb_{uuid1}   ← 知识库 A
├── collection: kb_{uuid2}   ← 知识库 B
└── collection: kb_{uuid3}   ← 知识库 C
```

- 每个知识库独立一个 Chroma Collection
- 集合名约定：`kb_{knowledge_base_id}`
- 删除知识库时同步删除集合

---

## 8. Agent 工作流设计

### 8.1 LangGraph 图结构

```
                  ┌──────────┐
                  │   START   │
                  └────┬─────┘
                       │
                       ▼
              ┌────────────────┐
              │   Query Router  │  ← 判断是否需要检索 / 直接回答 / 使用工具
              └────┬─────┬─────┘
                   │     │
          (需要检索) │     │ (直接回答)
                   │     ▼
                   │  ┌──────────────┐
                   │  │  Direct Gen   │
                   │  └──────┬───────┘
                   │         │
                   ▼         │
        ┌────────────────┐   │
        │ Query Rewriter │   │  ← 多轮上下文改写
        └───────┬────────┘   │
                │            │
                ▼            │
        ┌────────────────┐   │
        │   Retriever    │   │  ← Chroma 向量检索
        └───────┬────────┘   │
                │            │
                ▼            │
        ┌────────────────┐   │
        │  Doc Grader    │   │  ← 评估文档相关性，过滤无关文档
        └───────┬────────┘   │
                │            │
           (质量不够) │       │
           ┌────────┘        │
           ▼                 │
    ┌─────────────┐          │
    │ Web Search  │          │  ← 补充网络知识（可选工具）
    └──────┬──────┘          │
           │                 │
           ▼                 │
    ┌──────────────┐        │
    │ Hallucination│        │
    │   Grader     │────────┘  ← 评估生成答案是否有幻觉
    └──────┬───────┘
           │
      (有幻觉/不充分)
           │
           ▼
    ┌──────────────┐
    │ Answer Gen   │  ← 生成最终答案 + 引用标注
    └──────┬───────┘
           │
           ▼
    ┌──────────────┐
    │   Critic     │  ← 质量批评，决定是否需要重试
    └──────┬───────┘
           │
           ▼
          END
```

### 8.2 Agent 节点说明

| 节点 | 职责 | 实现方式 |
|------|------|----------|
| **Query Router** | 判断意图（检索/直接回答/工具），选择路径 | LLM with structured output |
| **Query Rewriter** | 结合对话历史改写查询，消除指代歧义 | LLM prompt |
| **Retriever** | 从 Chroma 检索相关切片 | Chroma + Embedding |
| **Doc Grader** | 评估检索结果相关性，过滤低质量文档 | LLM with structured output |
| **Web Search** | 补充外部知识（可选工具） | Tavily / SerpAPI |
| **Hallucination Grader** | 检查生成内容是否基于检索结果 | LLM with structured output |
| **Answer Generator** | 基于上下文生成带引用的答案 | LLM + citation formatting |
| **Critic** | 质量评估，决定是否重新生成或结束 | LLM with structured output |

### 8.3 Agent State 定义

```python
from typing import Annotated, Literal, Sequence
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages

class AgentState(TypedDict):
    """Agent 工作流状态"""
    messages: Annotated[list, add_messages]       # 对话消息列表
    question: str                                 # 当前问题
    rewritten_question: str                       # 改写后的问题
    kb_id: str | None                             # 知识库 ID
    documents: list[dict]                         # 检索到的文档列表
    filtered_documents: list[dict]                # 过滤后的文档
    generation: str                               # 生成的回答
    citations: list[dict]                         # 引用列表
    retrieval_grade: str                          # 检索质量评分
    hallucination_grade: str                      # 幻觉评分
    needs_web_search: bool                        # 是否需要网络搜索
    retry_count: int                              # 重试次数
    max_retries: int                              # 最大重试次数
    agent_thoughts: list[str]                     # Agent 思考过程
    tools_used: list[str]                         # 使用的工具列表
```

---

## 9. API 接口设计

### 9.1 聊天相关

#### `POST /api/v1/chat/completions`

SSE 流式聊天接口。

**请求体**:
```json
{
  "conversation_id": "uuid-or-null",
  "kb_id": "uuid-or-null",
  "message": "什么是 RAG 技术？",
  "model": "gpt-4o-mini",
  "temperature": 0.7,
  "stream": true,
  "agent_config": {
    "enable_web_search": true,
    "max_retries": 2,
    "tools": ["retrieval", "web_search"]
  }
}
```

**SSE 事件流**:
```
event: thinking
data: {"thought": "用户询问RAG技术，需要从知识库检索相关信息..."}

event: tool_call
data: {"tool": "retriever", "input": "RAG 技术", "result": "找到3篇相关文档"}

event: chunk
data: {"text": "RAG（Retrieval-Augmented Generation）是一种..."}

event: chunk
data: {"text": "结合检索和生成的AI技术。"}

event: done
data: {
  "message_id": "uuid",
  "conversation_id": "uuid",
  "citations": [
    {"chunk_id": "uuid", "content": "...", "document": "RAG导论.pdf", "page": 3, "score": 0.92}
  ],
  "tokens_input": 150,
  "tokens_output": 420,
  "latency_ms": 3200,
  "agent_trace": [...]
}
```

#### `GET /api/v1/chat/conversations`

获取对话列表。

#### `GET /api/v1/chat/conversations/{id}`

获取对话详情（含消息列表）。

#### `DELETE /api/v1/chat/conversations/{id}`

删除对话。

### 9.2 知识库相关

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/knowledge` | 知识库列表 |
| `POST` | `/api/v1/knowledge` | 创建知识库 |
| `GET` | `/api/v1/knowledge/{id}` | 知识库详情 |
| `PUT` | `/api/v1/knowledge/{id}` | 更新知识库 |
| `DELETE` | `/api/v1/knowledge/{id}` | 删除知识库（含 Chroma 集合） |

### 9.3 文档管理

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/v1/knowledge/{kb_id}/documents` | 上传文档（multipart） |
| `GET` | `/api/v1/knowledge/{kb_id}/documents` | 文档列表 |
| `GET` | `/api/v1/knowledge/{kb_id}/documents/{id}` | 文档详情 |
| `DELETE` | `/api/v1/documents/{id}` | 删除文档（含 Chroma 向量） |
| `POST` | `/api/v1/documents/{id}/reindex` | 重新索引文档 |

### 9.4 Agent 管理

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/agent/configs` | Agent 配置列表 |
| `POST` | `/api/v1/agent/configs` | 创建 Agent 配置 |
| `GET` | `/api/v1/agent/traces` | Agent 执行追踪列表 |
| `GET` | `/api/v1/agent/traces/{id}` | 追踪详情 |

### 9.5 数据分析

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/analytics/overview` | 总览统计 |
| `GET` | `/api/v1/analytics/daily` | 日趋势数据 |
| `GET` | `/api/v1/analytics/models` | 模型使用分布 |
| `GET` | `/api/v1/analytics/feedback` | 用户反馈统计 |

---

## 10. 部署方案

### 10.1 Docker Compose 配置

```yaml
version: "3.9"

services:
  mysql:
    image: mysql:8.0
    environment:
      MYSQL_ROOT_PASSWORD: ${MYSQL_ROOT_PASSWORD}
      MYSQL_DATABASE: rag_agent
    ports:
      - "3306:3306"
    volumes:
      - mysql_data:/var/lib/mysql
      - ./db/init.sql:/docker-entrypoint-initdb.d/init.sql
    command: --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci
    healthcheck:
      test: ["CMD", "mysqladmin", "ping", "-h", "localhost"]
      interval: 10s
      timeout: 5s
      retries: 5

  chroma:
    image: chromadb/chroma:latest
    ports:
      - "8000:8000"
    volumes:
      - chroma_data:/chroma/chroma
    environment:
      - IS_PERSISTENT=TRUE
      - PERSIST_DIRECTORY=/chroma/chroma
      - CHROMA_SERVER_CORS_ALLOW_ORIGINS=["*"]
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/heartbeat"]
      interval: 30s
      timeout: 10s
      retries: 3

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 3s
      retries: 5

  minio:
    image: minio/minio:latest
    ports:
      - "9000:9000"
      - "9001:9001"
    environment:
      MINIO_ROOT_USER: ${MINIO_ROOT_USER:-minioadmin}
      MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD:-minioadmin}
    volumes:
      - minio_data:/data
    command: server /data --console-address ":9001"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 30s
      timeout: 10s
      retries: 3

  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=mysql+aiomysql://root:${MYSQL_ROOT_PASSWORD}@mysql:3306/rag_agent?charset=utf8mb4
      - CHROMA_HOST=chroma
      - CHROMA_PORT=8000
      - REDIS_URL=redis://redis:6379/0
      - MINIO_ENDPOINT=minio:9000
      - MINIO_ACCESS_KEY=${MINIO_ROOT_USER:-minioadmin}
      - MINIO_SECRET_KEY=${MINIO_ROOT_PASSWORD:-minioadmin}
      - LITELLM_API_KEY=${LITELLM_API_KEY}
      - LANGCHAIN_TRACING_V2=true
      - LANGFUSE_PUBLIC_KEY=${LANGFUSE_PUBLIC_KEY}
      - LANGFUSE_SECRET_KEY=${LANGFUSE_SECRET_KEY}
    depends_on:
      mysql:
        condition: service_healthy
      chroma:
        condition: service_healthy
      redis:
        condition: service_healthy
      minio:
        condition: service_healthy
    volumes:
      - ./backend:/app
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

  worker:
    build:
      context: ./backend
      dockerfile: Dockerfile
    environment:
      - DATABASE_URL=mysql+aiomysql://root:${MYSQL_ROOT_PASSWORD}@mysql:3306/rag_agent?charset=utf8mb4
      - CHROMA_HOST=chroma
      - CHROMA_PORT=8000
      - REDIS_URL=redis://redis:6379/0
      - MINIO_ENDPOINT=minio:9000
      - MINIO_ACCESS_KEY=${MINIO_ROOT_USER:-minioadmin}
      - MINIO_SECRET_KEY=${MINIO_ROOT_PASSWORD:-minioadmin}
      - LITELLM_API_KEY=${LITELLM_API_KEY}
    depends_on:
      mysql:
        condition: service_healthy
      chroma:
        condition: service_healthy
      redis:
        condition: service_healthy
      minio:
        condition: service_healthy
    volumes:
      - ./backend:/app
    command: celery -A app.tasks.celery_app worker --loglevel=info --concurrency=2

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    ports:
      - "3000:80"
    depends_on:
      - backend

volumes:
  mysql_data:
  chroma_data:
  redis_data:
  minio_data:
```

### 10.2 环境变量示例

```bash
# .env.example

# MySQL
MYSQL_ROOT_PASSWORD=rag_agent_dev

# Chroma
CHROMA_PERSIST_DIR=./chroma_data

# Redis
REDIS_URL=redis://localhost:6379/0

# MinIO
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=minioadmin
MINIO_BUCKET=rag-documents

# LLM (LiteLLM)
LITELLM_API_KEY=sk-xxx
LITELLM_API_BASE=https://api.openai.com/v1

# LangFuse (可观测性)
LANGFUSE_PUBLIC_KEY=pk-xxx
LANGFUSE_SECRET_KEY=sk-xxx
LANGFUSE_HOST=https://cloud.langfuse.com

# Embedding
EMBEDDING_MODEL=BAAI/bge-large-zh-v1.5
EMBEDDING_DIMENSION=1024
```

### 10.3 启动命令

```bash
# 开发环境
docker compose up -d                    # 启动所有服务
docker compose up -d mysql chroma redis minio  # 仅启动基础设施
docker compose logs -f backend          # 查看后端日志

# 初始化
docker compose exec backend alembic upgrade head  # 执行数据库迁移

# 停止
docker compose down
docker compose down -v                  # 同时删除数据卷（谨慎）
```

---

## 11. 迭代路线图

### Phase 1：核心 RAG（2-3 周）

- [x] 项目骨架搭建（FastAPI + Nuxt 3）
- [x] Chroma 向量数据库集成
- [ ] 知识库 CRUD
- [ ] 文档上传与解析（PDF/DOCX/TXT/MD）
- [ ] 文档切片策略（固定大小/语义分割）
- [ ] Embedding 生成与 Chroma 写入
- [ ] 基础 RAG 检索问答（无 Agent）
- [ ] SSE 流式输出
- [ ] 前端聊天界面 v1

### Phase 2：Agent 能力（2-3 周）

- [ ] LangGraph Agent 图定义
- [ ] Query Router / Rewriter 实现
- [ ] Doc Grader（相关性过滤）
- [ ] Answer Generator（带引用标注）
- [ ] Critic（质量反馈回路）
- [ ] Agent 思考过程可视化
- [ ] 多工具支持（Web Search）

### Phase 3：增强优化（2 周）

- [x] 重排序器（Cross-Encoder Reranker）
- [x] 上下文压缩（滑动检索窗口）
- [x] 多轮对话优化（历史压缩）
- [x] 知识库多模态支持（图片 OCR）
- [x] 数据分析面板
- [x] LangFuse 全链路追踪

### Phase 4：生产就绪（已完成 ✅）

- [x] 用户认证与权限（JWT 注册/登录/Token 刷新/权限管理）
- [x] 文档导出（PDF/Word/TXT/Markdown 导出）
- [x] 知识库测试与标注（测试问题创建/审批/评分）
- [x] 用户反馈收集（消息评分/类别/评论/统计）
- [x] 性能优化（FastAPI 自动 Swagger 文档、数据库索引优化）
- [x] API 文档（FastAPI 自动生成 /docs + 详细 docstring）
- [x] 生产部署文档

### Phase 5：高级演进

- [x] GraphRAG 知识图谱增强
- [x] Multi-Agent 协作（Supervisor + Specialist）
- [x] Adaptive RAG（动态策略选择）
- [x] A/B 测试框架

[//]: # (- [ ] 向量库迁移评估（Chroma → Milvus）)
[//]: # (- [ ] 模型微调闭环)

#### Phase 5.1 GraphRAG 知识图谱增强

- 从文档分片中抽取实体与关系，构建以实体为节点、关系为边的有向知识图谱（networkx，按知识库存 JSON 文件持久化）。
- 图增强检索：向量检索 + 实体图多跳遍历召回相关分片，提升跨文档关联问答能力。
- 接口：
  - `POST /api/v1/graphrag/{kb_id}/build` 构建图谱（异步 Celery 任务）
  - `GET  /api/v1/graphrag/{kb_id}/stats` 图谱统计
  - `POST /api/v1/graphrag/{kb_id}/query` 图增强检索
  - `DELETE /api/v1/graphrag/{kb_id}` 删除图谱
- Agent 检索节点在图谱存在时自动启用图增强。

#### Phase 5.2 Multi-Agent 协作（Supervisor + Specialist）

- Supervisor 根据问题规划所需 Specialist：retrieval（知识库检索）、web（外部知识）、analysis（深度分析）。
- 各 Specialist 依次执行后由 Synthesizer 综合生成最终答案（LangGraph 编排）。
- 通过 Chat 接口 `strategy: "multi_agent"` 或 Adaptive 自动选择触发。

#### Phase 5.3 Adaptive RAG（动态策略选择）

- 由 LLM 对查询做复杂度/需求分类，结合知识库可用性、图谱是否存在，动态选择策略：
  `direct | naive | agent | graph | multi_agent | web`。
- 请求可显式指定 `strategy` 覆盖自动选择。
- Chat 接口默认开启（`ADAPTIVE_ENABLED=true`）。

#### Phase 5.4 A/B 测试框架

- 实验（Experiment）+ 变体（Variant）模型，支持流量分配与稳定哈希分配（同用户恒定命中同变体）。
- Chat 接口在实验激活时按变体配置覆盖 `model / temperature / strategy`，并自动上报回答事件。
- 接口：
  - `POST /api/v1/ab/experiments` 创建实验（含变体）
  - `GET  /api/v1/ab/experiments` 列表
  - `GET  /api/v1/ab/experiments/{id}` 详情
  - `PUT  /api/v1/ab/experiments/{id}` 更新（含状态）
  - `DELETE /api/v1/ab/experiments/{id}` 删除
  - `POST /api/v1/ab/experiments/{id}/variants` 添加变体
  - `DELETE /api/v1/ab/experiments/{id}/variants/{vid}` 删除变体
  - `POST /api/v1/ab/events` 上报事件
  - `GET  /api/v1/ab/experiments/{id}/results` 结果聚合（延迟/Token/评分/反馈）

---

## 附录 A：关键技术参考

| 技术 | 文档链接 |
|------|----------|
| LangChain | https://python.langchain.com/docs |
| LangGraph | https://langchain-ai.github.io/langgraph/ |
| Chroma | https://docs.trychroma.com/ |
| FastAPI | https://fastapi.tiangolo.com/ |
| Nuxt 3 | https://nuxt.com/docs |
| Element Plus | https://element-plus.org/ |
| LiteLLM | https://docs.litellm.ai/ |
| LangFuse | https://langfuse.com/docs |
| Celery | https://docs.celeryq.dev/ |

## 附录 B：SSE 流式前端接入示例

```typescript
// composables/useSSE.ts
export function useSSE() {
  const decoder = new TextDecoder();

  function connect(
    url: string,
    body: Record<string, unknown>,
    handlers: {
      onThinking?: (thought: string) => void;
      onToolCall?: (data: ToolCallData) => void;
      onChunk?: (text: string) => void;
      onDone?: (data: DoneData) => void;
      onError?: (error: Error) => void;
    }
  ): AbortController {
    const controller = new AbortController();

    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: controller.signal,
    }).then(async (response) => {
      const reader = response.body!.getReader();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.startsWith('event: ')) {
            const event = line.slice(7);
            // next line is data
          } else if (line.startsWith('data: ')) {
            const data = JSON.parse(line.slice(6));
            // dispatch based on current event
          }
        }
      }
    }).catch(handlers.onError);

    return controller;
  }

  return { connect };
}
```

---

> **文档版本**: v1.1  
> **更新内容**: 将向量数据库从 Milvus 替换为 Chroma（试用阶段）  
> **下一步**: 进入编码实现阶段，优先完成 Phase 1 核心 RAG 功能
