# CandleRag

> **CandleRag** 是一个融合 **RAG（检索增强生成）** 与 **Agent（智能代理）** 的开源智能问答系统（烛火寓意"点亮知识"），支持多知识库管理、混合检索、LangGraph 编排、知识库协作与分享。

[English](#english) | [中文文档](#中文文档)

---

## 功能特性

- **多知识库管理**：每个知识库独立 Embedding 模型、分块策略与 Chroma 向量集合。
- **混合检索**：稠密向量（语义）+ BM25 稀疏（精确串/ID/代码）+ RRF/加权融合，显著提升召回。
- **多种分块策略**：递归字符 / 语义分块 / 父子分块（小块检索 + 大块返回）。
- **Agent 编排（LangGraph）**：路由 → 改写 → 检索 → 评分 → 生成 → 反思 的完整工作流。
- **Adaptive RAG**：按查询复杂度动态选择 `direct / naive / agent / graph / multi_agent / web` 策略。
- **GraphRAG**：实体/关系抽取 + 图增强多跳检索。
- **可靠性增强**：Corrective RAG（检索置信度分级 + 拒答/联网兜底）、生成后 Faithfulness 校验、真实 Web 搜索（Tavily / SearXNG）。
- **工程化能力**：语义缓存、跨知识库全局检索、对话级长期摘要记忆、用户长期记忆（事实/偏好抽取与覆盖）、网页 URL 摄取。
- **复杂 PDF 混合解析**：规则（pdfplumber）/ 本地 OCR / 多模态 VLM 三级路由，并可选用 **MinerU** 作为高质量 L0 整文档解析后端（公式/表格/版面还原更优），按页级质量判定升级，控制成本。
- **知识库协作**：成员角色权限（owner/admin/editor/viewer）+ 分享链接，向后兼容存量公开库。
- **可观测与评测**：LangFuse 全链路追踪、Ragas 评测、A/B 测试、分析面板。
- **认证鉴权**：JWT 注册/登录/刷新、用户级权限。

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | Vue 3 + Vite + Pinia + vue-router + ECharts + marked + highlight.js（纯客户端 SPA，无 SSR） |
| 后端 | FastAPI + Python 3.11+ |
| Agent 编排 | LangGraph / LangChain |
| LLM 接入 | LiteLLM（统一模型网关） |
| 向量数据库 | Chroma |
| 元数据库 | MySQL 8.0+ |
| 缓存 / 异步任务 | Redis 7 + Celery |
| 文件存储 | MinIO |
| 可观测性 | LangFuse |

## 快速开始

### 方式一：Docker Compose（推荐）

```bash
# 1. 克隆仓库
git clone https://github.com/<your-org>/CandleRag.git
cd CandleRag

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，至少填入 LITELLM_API_KEY 与一个可用的 Embedding 端点（如本地 Ollama 的 bge-m3）

# 3. 一键启动所有服务
docker compose up -d

# 4. 访问
# 前端:        http://localhost:3000
# 后端 API:    http://localhost:8001/docs   (Swagger UI)
# MinIO 控制台: http://localhost:9001
```

> 后端在容器内监听 8000，经 `docker-compose.yml` 映射到宿主机 `8001`；前端容器映射 `3000`。

### 方式二：本地开发

**后端**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 启动基础设施（MySQL / Chroma / Redis / MinIO）
docker compose up -d mysql chroma redis minio

# 启动后端（数据库表由应用启动时自动创建/校验，无需 alembic）
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 另开一个终端启动异步文档处理 Worker
celery -A app.tasks.celery_app worker --loglevel=info
```

**前端**

```bash
cd frontend
npm install
npm run dev      # Vite 默认 http://localhost:5173，已内置 /api 代理到后端 8000
npm run build    # 生产构建输出到 dist/，由 nginx 托管
```

## 配置

所有可配置项见 [`.env.example`](.env.example)。核心变量：

| 变量 | 说明 | 默认 |
|------|------|------|
| `MYSQL_ROOT_PASSWORD` | MySQL 密码 | `rag_agent_dev` |
| `LITELLM_API_KEY` / `LITELLM_API_BASE` | LLM 网关密钥 / 地址 | — |
| `EMBEDDING_MODEL` | 嵌入模型（建议本地 Ollama `bge-m3`） | `bge-m3` |
| `CHROMA_HOST` / `CHROMA_PORT` | Chroma 地址 | `localhost` / `8000` |
| `REDIS_URL` | Redis 连接 | `redis://localhost:6379/0` |
| `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` | MinIO 凭据 | `minioadmin` |
| `SECRET_KEY` | JWT 签名密钥（**生产务必修改**） | — |

各高级特性（混合检索、Web 搜索、Corrective RAG、语义缓存、跨库检索、对话摘要、PDF 混合解析、用户记忆等）的开关与参数同样通过 `.env` 配置，详见 [docs/](docs/) 中各专题文档。

## 项目结构

```
CandleRag/
├── backend/                  # FastAPI 后端
│   ├── app/
│   │   ├── main.py           # 应用入口（路由注册、生命周期、建表）
│   │   ├── config/           # 配置（pydantic-settings）
│   │   ├── api/routes/       # API 路由（前缀统一为 /api/v1/*）
│   │   ├── core/agent/       # LangGraph Agent（nodes / graph / tools）
│   │   ├── core/rag/         # RAG 流水线（pipeline / retriever / reranker / pdf_hybrid_parser ...）
│   │   ├── core/memory/      # 用户长期记忆抽取
│   │   ├── core/graphrag/    # 知识图谱增强
│   │   ├── db/               # 模型、会话、向量存储
│   │   ├── services/         # 业务逻辑
│   │   ├── schemas/          # Pydantic 模式
│   │   └── tasks/            # Celery 任务（文档处理 / 记忆抽取）
│   └── requirements.txt
├── frontend/                 # Vue 3 + Vite 纯前端 SPA
│   └── src/
│       ├── views/            # 页面（Chat / Knowledge / Agent / Analytics / Evaluation / Memory ...）
│       ├── components/       # 组件（chat / layout / ui）
│       ├── composables/      # 组合式函数（含 SSE）
│       ├── stores/           # Pinia 状态
│       ├── api/              # API 客户端
│       └── styles/           # 设计系统
├── db/init.sql               # 数据库初始化（建表 + 索引）
├── docker-compose.yml        # 容器编排
├── .env.example              # 环境变量模板
└── docs/                     # 详细文档
```

## 文档

| 文档 | 内容 |
|------|------|
| [docs/architecture.md](docs/architecture.md) | 系统架构、数据模型、Agent 工作流、API 设计 |
| [docs/deployment.md](docs/deployment.md) | 生产部署、Nginx、安全、备份、排错 |
| [docs/roadmap.md](docs/roadmap.md) | 能力盘点与演进路线（混合检索 / 分块 / Web / Corrective RAG / 协作分享 等） |
| [docs/pdf-parsing.md](docs/pdf-parsing.md) | 复杂 PDF 混合解析（规则 / OCR / VLM 三级路由） |
| [docs/memory.md](docs/memory.md) | 用户长期记忆（抽取、主题键覆盖、冲突消解） |
| [docs/install.md](docs/install.md) | 本地依赖安装（含 Windows 环境） |

## 开发与安全

- **API 文档**：启动后端后访问 `http://<host>:<port>/docs`（Swagger）或 `/redoc`。
- **测试**：`cd backend && python -m pytest tests -q`（需 `pip install pytest pytest-asyncio`）。
- **安全漏洞**：请通过 [SECURITY.md](SECURITY.md) 中的渠道私下报告，勿在公开 Issue 中披露。

## 贡献

欢迎 Issue、PR 与讨论。提交前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。

## License

[MIT](LICENSE)

---

## English

**CandleRag** — an open-source RAG + Agent Intelligent Q&A System with multi-knowledge-base management, hybrid retrieval (dense + BM25 + RRF), LangGraph agent orchestration, Adaptive RAG, GraphRAG, reliability guards (Corrective RAG / Faithfulness), KB collaboration & sharing, complex-PDF hybrid parsing, and observability.

- **Stack**: Vue 3 + Vite (frontend) · FastAPI + LangGraph + Chroma + MySQL + Redis + Celery + MinIO (backend).
- **Quick start**: `cp .env.example .env && docker compose up -d` → frontend at `:3000`, API docs at `:8001/docs`.
- **Docs**: see [`docs/`](docs/). **Contributing**: [CONTRIBUTING.md](CONTRIBUTING.md). **License**: [MIT](LICENSE).
