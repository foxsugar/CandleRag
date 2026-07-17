# 能力盘点与演进路线


---

## 1. 现状（已完成，高完成度）

逐模块核查后确认以下能力**已具备**：

- **多知识库管理**：CRUD、每库独立 `embedding_model` / `chunk_strategy` / Chroma 集合。
- **文档 ingestion**：PDF / DOCX / TXT / MD / CSV / 图片上传，含 OCR 与复杂 PDF 混合解析（规则 / 本地 OCR / 多模态 VLM 三级路由；可选 **MinerU** 作为高质量 L0 整文档解析后端）。
- **检索与生成**：Chroma 向量检索 + 重排序（百炼 / 本地 CrossEncoder）+ 滑动窗口上下文压缩。
- **对话策略路由**：SSE 流式 + Adaptive RAG 动态选路（naive / agent / graph / multi_agent / direct / web）。
- **GraphRAG**：实体/关系抽取、图增强检索。
- **用户记忆**：对话中抽取事实/偏好并去重覆盖。
- **评测与运营**：Ragas 评估、分析、反馈、标注、导出、A/B 测试；LangFuse 全链路追踪；用户鉴权。

---

## 2. 缺口与落地情况

| 编号 | 能力 | 状态 |
|------|------|------|
| P0-1 | 混合检索（BM25 稀疏 + 稠密 + RRF） | ✅ 已实现 |
| P0-2 | 分块策略多样化（recursive / semantic / parent-child） | ✅ 已实现 |
| P1-3 | 真实 Web 搜索（Tavily / SearXNG） | ✅ 已实现 |
| P1-4 | Corrective RAG（检索置信度分级 + 拒答/联网护栏） | ✅ 已实现 |
| P1-5 | 生成后 Faithfulness 校验 | ✅ 已实现 |
| P2-6 | 语义缓存 | ✅ 已实现 |
| P2-7 | 跨知识库全局检索 | ✅ 已实现 |
| P2-8 | 对话级长期摘要记忆 | ✅ 已实现 |
| P2-9 | KB 协作 / 权限 / 分享 | ✅ 已实现 |
| P2-10 | 更多 ingestion 源（网页 URL） | ✅ 已实现 |
| P2-11 | 自动化测试（pytest 28 passed） | ✅ 已实现 |
| — | 语义缓存命中看板、模型微调闭环等 | ⏳ 待办 |

---

## 3. 已落地项要点

### 3.1 混合检索（P0-1）

在向量检索之外叠加 **BM25 稀疏召回**，用 **RRF**（或加权融合）融合两路：

- BM25 语料复用 Chroma 集合全量 chunk，按 `collection_name` 缓存，集合 `count` 变化即重建。
- 中文分词用 jieba + 正则保留连续英文/数字词元（命中 `EMP12345` / `API_KEY` 等）。
- 降级：embedding 缺失或向量异常时自动回退纯向量 / 纯 BM25。

配置（`.env`）：

```ini
HYBRID_ENABLED=True
HYBRID_USE_RRF=True
HYBRID_VECTOR_WEIGHT=0.6
HYBRID_LEXICAL_WEIGHT=0.4
HYBRID_RRF_K=60
HYBRID_CANDIDATES_MULT=2
```

### 3.2 分块策略多样化（P0-2）

`chunk_strategy.type` 支持 `recursive`（默认）/ `semantic` / `parent_child`。父子分块：Chroma 同时写 child（检索单元）与 parent（返回内容），DB 仅持久化 parent。

### 3.3 可靠性增强（P1-3/4/5）

- **Web 搜索**：`core/rag/web_search.py`，provider 支持 Tavily / SearXNG，打通 `web` 策略、Corrective 联网兜底、`web_search` 工具。
- **Corrective RAG**：`grade_retrieval` 按重排序分数做置信度分级，低质量转联网或诚实拒答。
- **Faithfulness**：`check_faithfulness` 生成后基于检索上下文校验，不忠实时追加 `⚠️` 提示。

配置：

```ini
WEB_SEARCH_ENABLED=True
WEB_SEARCH_PROVIDER=tavily
TAVILY_API_KEY=xxxx
CORRECTIVE_ENABLED=True
CORRECTIVE_MIN_RERANK_SCORE=0.05
FAITHFULNESS_ENABLED=True
FAITHFULNESS_MIN_SCORE=0.5
```

### 3.4 工程化增强（P2-6/7/8/10/11）

- **语义缓存**：`core/rag/semantic_cache.py`，进程内 LRU + 可选 Redis，余弦相似度判定命中。
- **跨库检索**：`ChatRequest.kb_ids` / `search_all` → `pipeline.retrieve_multi` 合并多集合 + 全局重排序。
- **对话摘要**：`core/memory/conversation_summary.py`，每 N 轮滚动压缩为 `conversations.summary`。
- **网页摄取**：`core/rag/url_ingest.py`（trafilatura → BeautifulSoup → 正则），`POST /knowledge/{kb_id}/ingest-url`。
- **自动化测试**：`backend/tests/` pytest 套件 28 passed（语义缓存 / 摘要 / 跨库 / Web / 可靠性 / 分块）。

配置：

```ini
SEMANTIC_CACHE_ENABLED=True
SEMANTIC_CACHE_SIMILARITY=0.96
CROSS_KB_ENABLED=True
CONV_SUMMARY_ENABLED=True
CONV_SUMMARY_TRIGGER_ROUNDS=4
URL_INGEST_ENABLED=True
```

### 3.5 KB 协作 / 权限 / 分享（P2-9）

让知识库从「全局共享」进化为「团队可协作、可授权、可分享」。

**角色权限模型**

| 角色 | 权限 |
|------|------|
| `owner` | 全部（含删除、转移所有权） |
| `admin` | 编辑设置、管理成员（不可删库/改 owner） |
| `editor` | 上传/删除文档、编辑设置、对话 |
| `viewer` | 只读（检索/对话） |

**向后兼容**：若知识库在 `kb_members` 中无任何成员记录（legacy 库），视为公开，所有已登录用户至少拥有 `viewer` 权限；新建知识库自动把创建者加入 `owner`。

**数据模型**

- `kb_members(kb_id, user_id, role)`：成员与角色（唯一约束 `uq_kb_user`）。
- `kb_shares(kb_id, token, permission, created_by, expires_at)`：分享链接（token 唯一）；`permission` 为 `view` 或 `edit`。

**权限校验点**

- 知识库 CRUD：`list` 仅返回有权库；`get`/`update` 需 viewer/editor；`delete` 需 owner；`ingest-url` 需 editor。
- 成员/分享管理：需 admin 及以上。
- 对话：指定 `kb_id`/`kb_ids` 时校验 viewer；`search_all` 自动过滤无权限库；携带有效 `kb_share_token` 可越权访问对应库。

**验证**：新建库自动归属创建者 owner；列表仅显有权库；未授权访问受保护库返回 403；分享链接（`/chat?kb=<id>&share=<token>`）可越权访问并对话。

---

## 4. 后续路线（待办）

1. 语义缓存命中率看板与成本可视化。
2. 向量库迁移评估（Chroma → Milvus，应对超大规模）。
3. 模型微调闭环。
4. 布局检测模型前置（YOLO/DiT）提升 PDF 复杂页路由精度。
5. 多模态 RAG（表格/图片单独索引）。
