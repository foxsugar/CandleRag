# 用户长期记忆（User Memory）

> 为系统增加「用户长期记忆」能力——自动从对话中抽取用户事实与偏好，跨会话沉淀，并在后续对话中注入，实现个性化。
> 关联：冲突消解设计见第 4 节。

---

## 1. 背景与目标

现有系统的「记忆」只局限于单次会话。用户级长期认知（「我是后端工程师」「偏好简洁回答」）无法跨会话保留。

目标：

1. **自动抽取**：每轮对话后，用小模型（百炼 `qwen-turbo`）异步从对话中抽取用户事实/偏好。
2. **长期沉淀**：记忆按 `user_id` 隔离存储于 MySQL，跨会话保留。
3. **对话注入**：后续对话开始前，检索该用户相关记忆并注入 prompt。
4. **可控可删**：提供开关与「我的记忆」管理页，满足合规与用户知情权。

### 设计取舍

| 项 | 决策 |
|---|---|
| 抽取模型 | 百炼 `qwen-turbo`（复用 LiteLLM 网关） |
| 抽取时机 | 每轮对话后异步（Celery 任务） |
| 存储 | MySQL `user_memory` 表 |
| 检索（MVP） | 按 `user_id` + `importance` 直查，取 top-k 注入 |
| 开关 | 用户级 `memory_enabled`，默认开启 |

---

## 2. 整体数据流

```
用户对话 ──► chat_completions
    ├─[1] 读 memory_enabled → 开启则查 top-k 记忆 → memory_block
    ├─[2] 各策略生成回答（memory_block 注入 system prompt）
    └─[3] 落库后 → extract_memory.delay(user_id, conversation_id) ──► Celery Worker
                                                              └─ 抽取 {facts, preferences, to_forget} → upsert/遗忘
```

---

## 3. 数据模型

### `users` 表新增字段

```sql
ALTER TABLE users ADD COLUMN memory_enabled TINYINT(1) NOT NULL DEFAULT 1;
```

### 新增 `user_memory` 表

```sql
CREATE TABLE user_memory (
    id           VARCHAR(20)  NOT NULL PRIMARY KEY,   -- 雪花 ID
    user_id      VARCHAR(20)  NOT NULL,
    mem_type     VARCHAR(20)  NOT NULL,               -- fact / preference
    content      TEXT         NOT NULL,
    mem_key      VARCHAR(50)  NULL,                   -- 主题键（见第 4 节）
    importance   FLOAT        NOT NULL DEFAULT 0.5,
    source       VARCHAR(20)  NOT NULL DEFAULT 'extracted',
    hit_count    INT          NOT NULL DEFAULT 0,
    last_used_at DATETIME(3)  NULL,
    expires_at   DATETIME(3)  NULL,
    created_at   DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at   DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_user_type (user_id, mem_type),
    INDEX idx_user_importance (user_id, importance)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 配置项

```python
MEMORY_ENABLED = True
MEMORY_LLM_MODEL = "openai/qwen-turbo"
MEMORY_RECENT_TURNS = 6
MEMORY_INJECT_TOP_K = 10
MEMORY_DEFAULT_IMPORTANCE = 0.5
```

---

## 4. 冲突消解：主题键（mem_key）确定性覆盖

### 4.1 问题现象

测试「我叫 tom」→「我叫 tony」时曾出现：

1. **整批误删**：`user_memory` 所有记忆被 `DELETE`（forget 用子串包含匹配，过宽）。
2. **最新值未入库**：「tony」既没保留也没记住。

根因：事实的「新增/更新」与「删除」都依赖 LLM 自由文本匹配 `content`，既脆弱又职责不清。

### 4.2 方案

为每条可归类事实/偏好分配稳定「主题键」（如 `name`、`occupation`、`pref_language`），用 `(user_id, mem_type, mem_key)` 做 upsert 唯一键。同类主题新陈述**直接覆盖**旧值，彻底移除对 `to_forget` 文本匹配的依赖。

| 问题 | 旧方案 | 新方案 |
|---|---|---|
| 整批误删 | `to_forget` 子串匹配，易误伤 | 不再按文本批量删；覆盖走 upsert 更新，零删除 |
| 最新值丢失 | 新值可能被塞进 `to_forget` | 新值进 `facts`，按 `key` upsert，**必入库** |
| tom→tony | 删 tom、tony 可能丢失 | `facts=[{key:"name", value:"用户叫 tony"}]` → 按 `name` 覆盖 |

### 4.3 抽取输出格式

```json
{
  "facts": [{"key": "name", "value": "用户叫 tony"}, {"key": "job", "value": "后端工程师"}],
  "preferences": [{"key": "style", "value": "偏好简洁回答"}],
  "to_forget": ["old_key_or_old_content"]
}
```

### 4.4 upsert 核心逻辑

```python
for mem_type, items in (("fact", facts), ("preference", prefs)):
    for item in items:
        key = item.get("key") or None
        content = item.get("value") or item.get("content")
        dup = next((m for m in existing if m.mem_type == mem_type and m.mem_key == key), None)
        if not dup and not key:
            dup = next((m for m in existing if m.mem_type == mem_type
                        and not m.mem_key and _normalize(m.content) == _normalize(content)), None)
        if dup:
            dup.content = content; dup.mem_key = key; dup.updated_at = now
        else:
            db.add(UserMemory(..., mem_key=key, content=content, ...))
```

### 4.5 实现清单

| 文件 | 改动 |
|---|---|
| `db/init.sql` | `user_memory` 加 `mem_key` 列 + `uq_user_mem_key` 唯一索引 |
| `backend/app/db/models/memory.py` | 加 `mem_key` 字段 + `UniqueConstraint` |
| `backend/app/db/session.py` | `init_db()` 幂等 `ALTER TABLE user_memory ADD COLUMN mem_key` |
| `backend/app/core/memory/extractor.py` | 重写 prompt（对象数组输出）+ upsert（按 key 覆盖）+ forget（按 key 优先） |
| `backend/app/api/routes/memory.py` | list 返回增加 `mem_key` |
| `frontend/src/api/memory.ts` + `MemoryView.vue` | 展示 `mem_key` |

### 4.6 验证

1. 启动后端（日志可见 `Migrated: added user_memory.mem_key`）。
2. 「我叫 tom」→ 记忆出现 `{key:"name", content:"用户叫 tom"}`。
3. 「我叫 tony」→ 同 key 记录 `content` 更新为「用户叫 tony」，**无删除、无新增重复行**。

---

## 5. 检索注入

在 `chat_completions` 开头，若开关开启：

```python
memory_block = ""
if settings.MEMORY_ENABLED and current_user.memory_enabled:
    memory_block = await build_memory_block(current_user.id, request.message)
```

`build_memory_block` 查该 `user_id` 记忆（`expires_at IS NULL OR > NOW()`），按 `importance` 降序取 `MEMORY_INJECT_TOP_K` 条，拼为：

```
[用户记忆]
- （事实）用户是后端工程师，主要用 Python
- （偏好）回答要带代码示例
```

注入各策略 system prompt。

---

## 6. 前端「我的记忆」管理页

- API：`GET /memory/`（列表）、`DELETE /memory/{id}`（删除）、`DELETE /memory/clear`（清空）。
- 页面 `src/views/MemoryView.vue`：类型标签、内容、重要度、命中次数；单条删除 + 一键清空（二次确认）。
- 设置页 `SettingsView.vue` 增加「启用长期记忆」开关，绑定 `authApi.updateMe({ memory_enabled })`。

---

## 7. 注意事项

- **合规**：记忆含用户隐私，必须提供查看/删除入口（本设计已含）。
- **成本**：每轮一次 qwen-turbo 调用，量小成本极低；可设 `MEMORY_EXTRACT_EVERY_TURN=False` 节流。
- **与知识库解耦**：记忆是「私人认知」，知识库是「公共知识」，二者隔离，互不影响检索。
