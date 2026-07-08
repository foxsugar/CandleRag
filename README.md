# RAG + Agent 智能问答系统

融合 **RAG（检索增强生成）** 与 **Agent（智能代理）** 的企业级智能问答系统。

## 技术栈一览

| 层级 | 技术 | 用途 |
|------|------|------|
| 前端 | Vue 3 + Vite + Pinia + vue-router + ECharts | 纯客户端渲染（SPA，无 SSR） |
| 状态管理 | Pinia + TypeScript | 前端状态 |
| 后端 API | FastAPI + Python 3.12+ | REST / SSE |
| Agent 编排 | LangGraph | 图工作流 |
| LLM 接入 | LiteLLM | 统一模型接口 |
| 向量数据库 | **Chroma** | 语义检索 |
| 元数据库 | MySQL 8.0+ | 结构化数据 |
| 缓存/任务 | Redis 7 + Celery | 异步处理 |
| 文件存储 | MinIO | 文档对象存储 |
| 可观测性 | LangFuse | LLM 追踪 |

## 项目架构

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

## 快速开始

### 方式一：Docker Compose（推荐）

```bash
# 1. 克隆仓库
git clone <repo-url>
cd rag_learn

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，填入你的 API Key

# 3. 一键启动所有服务
docker compose up -d

# 4. 查看日志
docker compose logs -f backend

# 5. 访问
# 前端: http://localhost:3000
# 后端 API: http://localhost:8000/docs
# MinIO 控制台: http://localhost:9001
```

### 方式二：本地开发

#### 后端

```bash
cd backend

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# .venv\Scripts\activate   # Windows

# 安装依赖
pip install -r requirements.txt

# 启动基础设施（MySQL / Chroma / Redis / MinIO）
docker compose up -d mysql chroma redis minio

# 启动后端
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

#### 前端（纯客户端渲染 SPA，无 SSR）

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器（Vite 默认 http://localhost:5173，已内置 /api 代理到后端 8000）
npm run dev

# 生产构建（输出到 dist/，由 nginx 托管，不再有 Node SSR 服务）
npm run build
```

## 项目结构

```
rag_learn/
├── backend/                   # FastAPI 后端
│   ├── app/
│   │   ├── main.py           # 应用入口
│   │   ├── config/           # 配置管理
│   │   ├── api/routes/       # API 路由
│   │   ├── core/agent/       # LangGraph Agent
│   │   ├── core/rag/         # RAG 流水线
│   │   ├── db/models/        # 数据模型
│   │   ├── db/vector_store.py # Chroma 集成
│   │   ├── services/         # 业务逻辑
│   │   ├── schemas/          # Pydantic 模式
│   │   └── tasks/            # Celery 任务
│   └── requirements.txt
├── frontend/                  # Vue 3 + Vite 纯前端 SPA
│   ├── src/
│   │   ├── views/            # 页面视图
│   │   ├── components/       # 组件（layout / chat / ui）
│   │   ├── composables/      # 组合式函数（含 SSE）
│   │   ├── stores/           # Pinia 状态
│   │   ├── api/              # API 客户端
│   │   └── styles/           # 设计系统
│   ├── nginx.conf            # 静态托管 + API 反向代理
│   └── Dockerfile            # 构建为静态文件并用 nginx 托管
├── db/init.sql               # 数据库初始化
├── docker-compose.yml        # 容器编排
├── .env.example              # 环境变量模板
└── DOC.md                    # 详细设计文档
```

## 环境变量说明

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `MYSQL_ROOT_PASSWORD` | MySQL 密码 | `rag_agent_dev` |
| `LITELLM_API_KEY` | LLM API Key | — |
| `LITELLM_API_BASE` | LLM API 地址 | `https://api.openai.com/v1` |
| `EMBEDDING_MODEL` | 嵌入模型 | `BAAI/bge-large-zh-v1.5` |
| `MINIO_ROOT_USER` | MinIO 用户名 | `minioadmin` |
| `MINIO_ROOT_PASSWORD` | MinIO 密码 | `minioadmin` |

## API 文档

启动后端后访问:

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

### 核心 API

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/v1/chat/completions` | SSE 流式聊天 |
| `GET` | `/api/v1/chat/conversations` | 对话列表 |
| `POST` | `/api/v1/knowledge` | 创建知识库 |
| `POST` | `/api/v1/knowledge/{kb_id}/documents` | 上传文档 |
| `GET` | `/api/v1/agent/traces` | Agent 追踪 |

## 迭代路线

1. **Phase 1** (2-3周): 核心 RAG — 知识库管理、文档处理、基础问答
2. **Phase 2** (2-3周): Agent 能力 — LangGraph 工作流、工具调用、质量评估
3. **Phase 3** (2周): 增强优化 — 重排序、多轮对话、分析面板
4. **Phase 4** (2周): 生产就绪 — 认证、权限、性能优化

## License

MIT
