# 系统架构设计

> 本文描述 **CandleRag**（RAG + Agent 智能问答系统）的整体架构、数据模型、Agent 工作流与 API 设计。
> 向量库：Chroma（试用/中小规模）；元数据库：MySQL 8.0+。

---

## 1. 项目目标

构建融合 **RAG（检索增强生成）** 与 **Agent（智能代理）** 的问答系统：

- **RAG**：基于私有知识库精准检索 + 大模型生成可信回答（带引用）。
- **Agent**：自主规划、多步推理、工具调用、自我反思。
- **多轮对话**：维护上下文，支持追问与澄清。
- **知识管理**：文档上传、自动切片、向量化索引。
- **可观测性**：全链路追踪、成本监控、质量评估。

---

## 2. 技术栈

### 前端

| 技术 | 用途 |
|------|------|
| Vue 3 | UI 框架（组合式 API + `<script setup>`） |
| Vite | 构建工具（纯客户端 SPA，无 SSR） |
| Pinia | 状态管理 |
| vue-router | 前端路由 |
| ECharts | 分析页图表 |
| marked + highlight.js | Markdown 渲染与代码高亮 |

> 注：早期设计稿曾计划使用 Nuxt 3 / Element Plus / UnoCSS，当前实现已统一为上述 Vue 3 + Vite 技术栈。

### 后端

| 技术 | 用途 |
|------|------|
| FastAPI | API 框架（REST + SSE） |
| LangGraph / LangChain | Agent 图工作流 / RAG 编排 |
| LiteLLM | 统一 LLM 接口网关 |
| Chroma | 向量数据库 |
| SQLAlchemy 2.x（async） | ORM（aiomysql 驱动） |
| Celery + Redis | 异步任务（文档处理 / 记忆抽取） |
| MinIO | 对象存储（原始文档） |
| LangFuse | LLM 可观测性 |

---

## 3. 整体架构

```
┌─────────────────────────────────────────────────────────────┐
│            Vue 3 + Vite 前端（纯客户端渲染 SPA）              │
│   由 nginx 托管静态文件，通过反向代理调用后端 API / SSE       │
└─────────────────────────┬───────────────────────────────────┘
                          │ HTTP / SSE（同源代理，无跨域）
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                  FastAPI Backend                             │
│  ┌───────────┐  ┌─────────────┐  ┌─────────────────────┐   │
│  │ API Routes │  │ LangGraph   │  │ Services (RAG/Agent) │   │
│  │ (SSE)      │  │ Agent Graph │  │                     │   │
│  └───────────┘  └─────────────┘  └─────────────────────┘   │
└──────┬──────────────────┬──────────────────┬────────────────┘
       │                  │                  │
       ▼                  ▼                  ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────────┐
│   MySQL 8.0  │  │   Chroma     │  │ Celery + Redis    │
│  (元数据)     │  │  (向量检索)   │  │ (异步文档处理)    │
└──────────────┘  └──────────────┘  └────────┬─────────┘
                                             │
                                             ▼
                                      ┌──────────────┐
                                      │    MinIO      │
                                      │  (文件存储)    │
                                      └──────────────┘
```

### 分层职责

| 层级 | 职责 |
|------|------|
| 展示层 | Vue 3 组件、SSE 流式展示、交互管理 |
| 接入层 | API 路由、认证鉴权（JWT）、CORS |
| 编排层 | LangGraph Agent 工作流（路由/规划/推理/检索/生成/评估） |
| 服务层 | RAG Pipeline、文档处理、知识库管理、对话管理 |
| 数据层 | MySQL（结构化元数据）、Chroma（向量索引）、MinIO（文件） |
| 任务层 | Celery 异步处理文档解析、切片、嵌入、记忆抽取 |

---

## 4. 前端结构

```
frontend/src/
├── views/            # 页面：Chat / Knowledge / KnowledgeDetail / Agent / Analytics / Evaluation / Memory / Settings / Login / Register
├── components/
│   ├── chat/         # ChatWindow / MessageBubble / ChatInput / CitationCard / AgentThought / FeedbackBar / DocumentViewer ...
│   ├── layout/       # AppLayout / Sidebar / Topbar
│   └── ui/           # AppIcon / BaseModal / EChart / ToastHost
├── composables/      # useChat（SSE 订阅）/ useKnowledge / useAuth ...
├── stores/           # Pinia 状态（chat / auth / knowledge ...）
├── api/              # API 客户端（knowledge / chat / auth / memory ...）
├── router/           # 前端路由
└── styles/           # 设计系统
```

核心交互：`ChatInput` → `useChat().sendMessage()` → `POST /api/v1/chat/completions`(SSE) → 逐块解析事件（`thinking` / `tool_call` / `chunk` / `done`）→ 增量渲染 + 引用展示。

---

## 5. 后端结构

```
backend/app/
├── main.py                  # 应用入口：路由注册、生命周期、启动建表
├── config/settings.py      # 配置（pydantic-settings，读取 .env）
├── api/routes/             # chat / knowledge / document / agent / analytics / auth /
│                           # feedback / export / annotation / evaluation / graphrag / ab / memory
├── core/
│   ├── agent/              # graph / state / nodes / tools（LangGraph 编排）
│   ├── rag/                # pipeline / retriever / reranker / context_builder /
│   │                       # query_rewriter / web_search / reliability / semantic_cache /
│   │                       # url_ingest / pdf_hybrid_parser / chunking / embeddings
│   ├── memory/             # 用户长期记忆抽取与冲突消解
│   └── graphrag/           # 实体/关系抽取 + 图增强检索
├── db/                     # session / models / vector_store
├── services/               # knowledge / document / conversation 业务逻辑
├── schemas/                # Pydantic 请求/响应模式
└── tasks/                  # celery_app / document_tasks / memory_tasks / evaluation_task
```

路由统一前缀 `/api/v1/*`（如 `/api/v1/chat`、`/api/v1/knowledge`、`/api/v1/auth`）。

---

## 6. 数据模型

### 6.1 核心表

- **knowledge_bases**：知识库（名称、描述、embedding 模型、分块策略、对应 Chroma 集合名）。
- **documents**：文档（文件名、类型、大小、状态 pending/processing/indexed/failed、页数、切片数）。
- **document_chunks**：切片（序号、文本、字符数、chroma_id、元数据）。父子分块时 Chroma 同时写 child（检索单元）与 parent（返回内容），DB 仅持久化 parent。
- **conversations**：对话（标题、关联知识库、Agent 配置、消息数、token 数、`summary` 长期摘要列）。
- **messages**：消息（角色、内容、agent_trace、citations、token、延迟、模型）。
- **users**：用户（JWT 凭证、`memory_enabled` 开关）。
- **user_memory**：用户长期记忆（`mem_key` 主题键 + 内容 + 重要度 + 来源 + 命中统计）。
- **kb_members / kb_shares**：知识库协作成员与分享链接（见 [roadmap.md](roadmap.md) P2-9）。
- 其他：message_feedback、knowledge_annotations、agent_configs、ab_experiments 等。

实体关系：`knowledge_bases 1—N documents 1—N document_chunks`；`conversations 1—N messages`；`conversations N—1 knowledge_bases`（可选）。

### 6.2 数据库初始化与迁移

- `db/init.sql` 提供完整建表语句（InnoDB / utf8mb4）。
- 应用启动时由 `init_db()` 通过 `Base.metadata.create_all` 自动建表/校验，并幂等执行少量 `ALTER TABLE`（如补充 `conversations.summary`），**无需 alembic**。

---

## 7. 向量库（Chroma）集成

- 每个知识库对应一个独立 Chroma Collection，命名约定 `kb_{knowledge_base_id}`，天然隔离。
- 检索封装于 `core/rag/retriever.py` 的 `ChromaRetriever`：支持纯向量检索与**混合检索**（向量 + BM25 稀疏 + RRF/加权融合）。
- 删除知识库时同步删除对应集合。

---

## 8. Agent 工作流（LangGraph）

```
START → Query Router ─┬─(直接回答)─▶ Direct Gen ─────────┐
                       └─(需要检索)─▶ Query Rewriter       │
                                        ▼                  │
                                     Retriever            │
                                        ▼                  │
                                     Doc Grader           │
                                   (质量不够)│             │
                                            ▼             │
                                        Web Search        │
                                            ▼             │
                                    Hallucination Grader  │
                                            ▼             │
                                       Answer Generator ──┤
                                            ▼             │
                                          Critic ─────────┘(决定是否重试)
                                            ▼
                                           END
```

| 节点 | 职责 |
|------|------|
| Query Router | 意图分类（检索/直接回答/工具），选择路径 |
| Query Rewriter | 结合历史改写查询，消除指代歧义 |
| Retriever | Chroma 混合检索相关切片 |
| Doc Grader | 评估相关性，过滤低质文档 |
| Web Search | 联网补充（Tavily / SearXNG） |
| Hallucination Grader | 校验生成是否基于检索内容 |
| Answer Generator | 生成带引用的答案 |
| Critic | 质量评估，决定是否重试 |

Adaptive RAG 在此基础上由 LLM 对查询做复杂度分类，动态选择 `direct / naive / agent / graph / multi_agent / web` 策略；请求亦可显式指定 `strategy` 覆盖。

---

## 9. 复杂 PDF 混合解析（含 MinerU 可选后端）

复杂 PDF（多栏、表格、公式、图表、扫描件）采用**三级混合路由**，在页面级做「先便宜、后昂贵」的解析以控制成本：

```
L0 规则解析（pdfplumber 文本 + 表格）        ← 绝大多数页停在这里（零额外成本）
        ↓ 质量校验不通过
L1 本地 OCR（渲染整页 + PaddleOCR/Tesseract） ← 扫描件兜底
        ↓ 仍不达标 / 视觉复杂页
L2 多模态 VLM（页面渲染图 → Markdown）        ← 仅复杂页，占比通常 < 15%
```

- **可选 MinerU 后端**：将 `PDF_RULE_BACKEND=mineru` 后，L0 改为调用 [MinerU](https://github.com/opendatalab/MinerU) 对整篇 PDF 做一次高质量解析（输出 Markdown 并按 `page_idx` 重建逐页内容，便于溯源切片）。MinerU 在公式、表格、版面还原上显著优于纯 pdfplumber；解析失败或超时自动回退 pdfplumber 逐页流程。
- 实现见 `core/rag/pdf_hybrid_parser.py`（含 `_run_mineru` / `_parse_with_mineru_backend`），详细路由策略、质量校验、配置项与启用步骤见 [docs/pdf-parsing.md](pdf-parsing.md)。

## 10. API 设计（核心）

所有接口前缀 `/api/v1`。完整定义见启动后的 Swagger：`/docs`。

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/v1/chat/completions` | SSE 流式聊天（支持 `kb_id` / `kb_ids` / `search_all` / `strategy` / `kb_share_token`） |
| `GET` | `/api/v1/chat/conversations` | 对话列表 |
| `GET/POST` | `/api/v1/knowledge` | 知识库列表 / 创建 |
| `GET/PUT/DELETE` | `/api/v1/knowledge/{id}` | 知识库详情 / 更新 / 删除 |
| `POST` | `/api/v1/knowledge/{kb_id}/documents` | 上传文档（multipart） |
| `POST` | `/api/v1/knowledge/{kb_id}/ingest-url` | 网页 URL 摄取 |
| `GET/POST` | `/api/v1/knowledge/{kb_id}/members` | 成员列表 / 邀请（admin） |
| `GET/POST` | `/api/v1/knowledge/{kb_id}/shares` | 分享链接列表 / 生成（admin） |
| `POST` | `/api/v1/graphrag/{kb_id}/build` | 构建知识图谱 |
| `GET` | `/api/v1/agent/traces` | Agent 执行追踪 |
| `GET` | `/api/v1/analytics/overview` | 分析总览 |
| `POST` | `/api/v1/auth/login` | 登录获取 JWT |

### 9.1 SSE 事件流示例

```
event: thinking
data: {"thought": "用户询问RAG技术，需要从知识库检索相关信息..."}

event: tool_call
data: {"tool": "retriever", "input": "RAG 技术", "result": "找到3篇相关文档"}

event: chunk
data: {"text": "RAG（Retrieval-Augmented Generation）是一种..."}

event: done
data: {"message_id": "...", "conversation_id": "...", "citations": [...], "tokens_input": 150, "tokens_output": 420}
```
