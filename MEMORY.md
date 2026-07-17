# 用户记忆功能设计文档（User Memory）

> 状态：设计稿（待评审） · 适用版本：雪花 ID 改造后的后端（主键 `VARCHAR(20)`）
> 目标：为智能体/知识库应用增加"用户长期记忆"能力——自动从对话中抽取用户事实与偏好，跨会话沉淀，并在后续对话中注入，实现个性化。

---

## 1. 背景与目标

现有系统的"记忆"只局限于单次会话（`conversation` / `message`）。用户级长期认知（"我是后端工程师""偏好简洁回答"）无法跨会话保留。

本功能目标：

1. **自动抽取**：每轮对话后，用小模型（百炼 API）异步从对话中抽取用户事实/偏好。
2. **长期沉淀**：记忆按 `user_id` 隔离存储于 MySQL，跨会话保留。
3. **对话注入**：后续对话开始前，检索该用户相关记忆并注入 prompt，实现个性化。
4. **可控可删**：提供开关与"我的记忆"管理页，满足合规与用户知情权。

### 设计取舍（已确认）

| 项 | 决策 |
|---|---|
| 抽取模型 | 百炼 API `qwen-turbo`（复用现有 LiteLLM 网关，零新增依赖） |
| 抽取时机 | **每轮对话后异步抽取**（Celery 任务，不阻塞响应） |
| 存储 | MySQL `user_memory` 表（结构化、可编辑、可删除） |
| 检索（MVP） | 按 `user_id` + `importance` 直查，取 top-k 注入 |
| 开关 | **用户级开关** `memory_enabled`，默认开启 |
| 前端 | 设置页加开关 + 新增"我的记忆"管理页 |

---

## 2. 整体数据流

```
用户对话 ──► chat_completions
                │
                ├─[1] 读 memory_enabled
                │     ├─ 开启：查询该用户 top-k 记忆 → memory_block
                │     └─ 关闭：跳过
                │
                ├─[2] 各策略生成回答（memory_block 注入 system prompt）
                │
                └─[3] _save_and_log 落库后
                      └─► extract_memory.delay(user_id, conversation_id)  ──► Celery Worker
                                                                              │
                                                                              ├─ 取最近 N 轮消息
                                                                              ├─ 取该用户已有记忆摘要
                                                                              ├─ 调 qwen-turbo 抽取 {facts, preferences, to_forget}
                                                                              └─ upsert / 遗忘 → user_memory 表
```

---

## 3. 数据模型

### 3.1 `users` 表新增字段（开关）

```sql
ALTER TABLE users ADD COLUMN memory_enabled TINYINT(1) NOT NULL DEFAULT 1;
```

```python
# app/db/models/user.py
memory_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
```

### 3.2 新增 `user_memory` 表

```sql
CREATE TABLE user_memory (
    id           VARCHAR(20)  NOT NULL PRIMARY KEY,   -- 雪花 ID
    user_id      VARCHAR(20)  NOT NULL,               -- 关联 users.id
    mem_type     VARCHAR(20)  NOT NULL,               -- fact / preference
    content      TEXT         NOT NULL,               -- 记忆正文
    importance   FLOAT        NOT NULL DEFAULT 0.5,   -- 0~1，排序/衰减用
    source       VARCHAR(20)  NOT NULL DEFAULT 'extracted', -- extracted / manual
    hit_count    INT          NOT NULL DEFAULT 0,     -- 被注入次数
    last_used_at DATETIME(3)  NULL,                   -- 最近注入时间（衰减）
    expires_at   DATETIME(3)  NULL,                   -- 过期时间（NULL=永久）
    created_at   DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at   DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_user_type (user_id, mem_type),
    INDEX idx_user_importance (user_id, importance)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

```python
# app/db/models/memory.py
class UserMemory(Base, SnowflakeMixin, TimestampMixin):
    __tablename__ = "user_memory"
    user_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    mem_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    importance: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="extracted")
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(3), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(3), nullable=True)
```

> 记忆类型 MVP 仅 `fact`（事实）与 `preference`（偏好）两类；`profile`/`episodic` 留作二期。

---

## 4. 配置项（`settings.py`）

```python
# ── 用户记忆（Memory）──
MEMORY_ENABLED: bool = True                 # 全局总开关（运维可关）
MEMORY_LLM_MODEL: str = "openai/qwen-turbo" # 抽取用轻量模型（百炼）
MEMORY_EXTRACT_EVERY_TURN: bool = True      # 每轮抽取（True）或按策略节流
MEMORY_RECENT_TURNS: int = 6                # 抽取时回看的对话轮数
MEMORY_INJECT_TOP_K: int = 10               # 注入 prompt 的记忆条数
MEMORY_DEFAULT_IMPORTANCE: float = 0.5      # 新记忆默认重要度
```

---

## 5. 抽取模块 `app/core/memory/extractor.py`

复用现有 `graphrag/builder.py` 的 `_call_llm_json` 范式（LiteLLM + 百炼网关 + JSON 容错解析）。

**Prompt 设计**（system）：

```
你是一个用户记忆抽取助手。从对话中抽取关于用户的稳定信息。
只抽取明确提及、跨会话仍有价值的内容，不要抽取一次性闲聊。

输入：最近对话 + 该用户已有记忆摘要。
输出 JSON：
{
  "facts": ["用户是后端工程师，主要用 Python"],
  "preferences": ["回答要带代码示例", "偏好简洁风格"],
  "to_forget": ["用户已离职（覆盖旧记忆）"]
}
规则：
- facts：客观事实（身份、技能、环境、约束）
- preferences：表达出的偏好（格式、详略、语气）
- to_forget：与已有记忆冲突、需删除的内容
- 没有可抽取的返回空数组
```

**核心函数**：

```python
async def extract_memories(user_id: str, conversation_id: str) -> dict:
    """读取最近 N 轮 + 已有记忆摘要 → 调 LLM → 返回结构化增量"""
    ...

async def upsert_memory(user_id, mem_type, content, importance):
    """同用户同类型 + content 归一化去重：存在则更新 importance/updated_at，否则新增"""
    ...

async def forget_memories(user_id, to_forget_list):
    """匹配 content 相似项 → 删除/标记过期"""
    ...
```

去重策略（MVP）：对 `content` 做归一化（去空格、转小写），与同用户同类型已有记录比对；命中则更新，未命中则插入。语义级去重（向量相似）留作二期。

---

## 6. Celery 任务 `app/tasks/memory_tasks.py`

完全照搬 `document_tasks.py` 的任务范式：

```python
from celery_app import celery_app
from app.db.session import async_session
import asyncio

@celery_app.task(bind=True, max_retries=3, default_retry_delay=10, name="extract_memory")
def extract_memory(self, user_id: str, conversation_id: str):
    async def _run():
        async with async_session() as db:
            # 1. 读 user.memory_enabled（任务内二次校验，防止开关中途变更）
            # 2. 取最近 MEMORY_RECENT_TURNS 轮消息
            # 3. 取该用户已有记忆摘要
            # 4. extract_memories(...) → upsert / forget
    asyncio.run(_run())
```

**注册**：在 `app/tasks/celery_app.py` 末尾追加 `from app.tasks import memory_tasks`（与 `document_tasks` 同位置）。

**触发点**：`chat.py` 的 `_save_and_log` 末尾（所有策略共用落库点）：

```python
if settings.MEMORY_ENABLED:
    from app.tasks.memory_tasks import extract_memory
    extract_memory.delay(user_id, conversation_id)
```

---

## 7. 检索注入（个性化）

在 `chat_completions` 开头（已知 `current_user.id` 与 `request.message` 后），若开关开启：

```python
memory_block = ""
if settings.MEMORY_ENABLED and current_user.memory_enabled:
    memory_block = await build_memory_block(current_user.id, request.message)
```

`build_memory_block` 逻辑：
1. 查该 `user_id` 的记忆，`expires_at IS NULL OR expires_at > NOW()`。
2. 按 `importance` 降序取 `MEMORY_INJECT_TOP_K` 条，更新 `hit_count` / `last_used_at`。
3. 拼为：

```
[用户记忆]
- （事实）用户是后端工程师，主要用 Python
- （偏好）回答要带代码示例
```

**注入位置**（各策略 system prompt 追加该块）：
- `direct` / `rag` / `graph` 模式：在 `messages` 构造处追加 system 消息。
- `agent` / `multi_agent` 模式：将 `memory_block` 作为 system 上下文传入 `run_agent_stream`（需在该函数签名增加 `memory_block` 参数，或在 history 前注入）。

> 注入要克制：仅取高重要、未过期、与当前 query 弱相关的通用记忆；精确相关性检索（向量）留作二期。

---

## 8. 开关（前端 + 后端）

- **后端**：`User.memory_enabled` 字段；`auth.py` 的 `update_me` 已通过 `UserUpdate` schema 通用更新，无需新接口。
- **Schema**：`app/schemas/auth.py` 的 `UserInfo` / `UserUpdate` 增加 `memory_enabled: bool`。
- **前端**：
  - `api/auth.ts` 的 `UserInfo` 接口加 `memory_enabled: boolean`。
  - `stores/auth.ts` 用户状态同步该字段。
  - `SettingsView.vue` 增加"启用长期记忆"开关，绑定 `authApi.updateMe({ memory_enabled })`。

---

## 9. 前端"我的记忆"管理页

### 9.1 新增 API `src/api/memory.ts`

```ts
export const memoryApi = {
  list: () => request<{ items: MemoryItem[] }>('/memory/'),
  delete: (id: string) => request(`/memory/${id}`, { method: 'DELETE' }),
  clear: () => request('/memory/clear', { method: 'DELETE' }),
}
```

### 9.2 后端接口 `app/api/routes/memory.py`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/memory/` | 当前用户记忆列表（按 importance 降序） |
| DELETE | `/memory/{id}` | 删除指定记忆 |
| DELETE | `/memory/clear` | 清空当前用户全部记忆 |

### 9.3 前端页面 `src/views/MemoryView.vue`

- 列表展示：类型标签（`fact`/`preference`）、内容、重要度、创建时间、命中次数。
- 操作：单条删除、一键清空（带二次确认）。
- 路由：在 `router/index.ts` 增加 `/memory` 懒加载路由，并在导航栏/设置入口添加跳转。

---

## 10. 编码任务拆分（实现阶段参考）

**后端**
1. `app/db/models/memory.py` + `user.py` 加字段 + `__init__.py` 注册。
2. `db/init.sql` 增加 `user_memory` 表与 `users.memory_enabled`。
3. `app/schemas/auth.py` 增加 `memory_enabled` 字段。
4. `app/core/memory/extractor.py` 抽取与 upsert 逻辑。
5. `app/tasks/memory_tasks.py` + `celery_app.py` 注册。
6. `app/api/routes/memory.py` CRUD 接口 + 路由注册。
7. `app/api/routes/chat.py` 注入 `memory_block` + 触发任务。
8. `settings.py` 增加配置项。

**前端**
9. `src/api/memory.ts`。
10. `src/api/auth.ts` + `stores/auth.ts` 同步 `memory_enabled`。
11. `src/views/SettingsView.vue` 增加开关。
12. `src/views/MemoryView.vue` + `router/index.ts` 路由 + 导航入口。

---

## 11. 注意事项

- **合规**：记忆含用户隐私，必须提供查看/删除入口（本设计已含）；可考虑默认关闭或首次使用弹窗告知。
- **成本**：每轮一次 qwen-turbo 调用，量小成本极低；可在 `MEMORY_EXTRACT_EVERY_TURN=False` 时改为按会话/按 N 轮节流。
- **衰减**：`importance` + `last_used_at` 为二期"遗忘机制"预留；MVP 暂不自动衰减，仅支持手动删除。
- **多实例**：Celery Worker 多节点无状态，记忆存储于 MySQL，天然支持；雪花 ID 已按节点配置 `worker_id` 避免冲突。
- **与知识库解耦**：记忆是"私人认知"，知识库是"公共知识"，二者隔离，互不影响检索。
```
