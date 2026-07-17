# 用户记忆冲突消解设计（主题键覆盖方案）

> 状态：已实现 · 关联文档：`MEMORY.md`
> 适用版本：雪花 ID 后端 + Celery 异步抽取

---

## 1. 问题现象

测试场景：同一用户先说「我叫 tom」，随后又说「我叫 tony」。

观察到的异常（Celery 异步抽取任务日志）：

1. **整批记忆被误删**：该用户 `user_memory` 表中**所有**记忆都被 `DELETE`，而不只是「tom」这一条。
2. **最新值未入库**：说「tony」之后，系统既没有保留「tom」也没有记住「tony」——用户期望的是**记住最新的 tony**。

---

## 2. 根因分析

### 2.1 整批误删（forget 匹配过宽）

旧 `extractor.py` 的遗忘逻辑用「子串包含」匹配：

```python
if _normalize(m.content) == norm or norm in _normalize(m.content):
    await db.delete(m)
```

当 LLM 在 `to_forget` 中返回了较短 / 宽泛的串（如 `"我"`、`"叫"`，或把整段已有记忆摘要作为一条 `to_forget`）时，它会成为**所有记忆的子串**，导致 `db.delete(m)` 被批量触发。

### 2.2 最新值未入库（事实与遗忘职责混淆）

旧 prompt 中 `to_forget` 定义为「与已有记忆冲突、应当删除的内容」。LLM 容易把**新值本身**（「我叫 tony」）也塞进 `to_forget`，而不是放进 `facts`。结果：

- 「tom」被 `to_forget` 匹配删除；
- 「tony」没有进入 `facts`，因此从未 `upsert` 入库。

根因是：**事实的「新增 / 更新」与「删除」都依赖 LLM 自由文本匹配 `content`，既脆弱又职责不清**。

---

## 3. 临时修复（已落地，仍保留）

在引入主题键前，先做了两层防御（见 `extractor.py`）：

1. prompt 明确：新事实必须进 `facts`；`to_forget` 只写被推翻旧记忆的近似原文，且不得放新值。
2. forget 匹配增加 `len(norm) < 4` 长度门槛，跳过过短串，避免「我」「叫」这类整批误删。

这降低了误删概率，但**未根治**：仍依赖 `content` 文本匹配，tom→tony 覆盖的可靠性不足。

---

## 4. 最终方案：主题键（mem_key）确定性覆盖

核心思想：**为每条可归类的事实 / 偏好分配一个稳定的「主题键」**（如 `name`、`occupation`、`pref_language`），用 `(user_id, mem_type, mem_key)` 做 upsert 唯一键。

- 同类主题的新陈述**直接覆盖**旧值（更新 `content` + `updated_at`），无需删除。
- 彻底移除对 `to_forget` 文本匹配的依赖；`to_forget` 退化为可选的「按 key 显式遗忘」（用户明确要求「忘了 X」时）。

### 4.1 为什么能解决两个 bug

| 问题 | 旧方案 | 新方案 |
|---|---|---|
| 整批误删 | `to_forget` 子串匹配，易误伤 | 不再按文本批量删；覆盖走 upsert 更新，零删除 |
| 最新值丢失 | 新值可能被塞进 `to_forget` | 新值进 `facts` 数组，按 `key` upsert，**必入库** |
| tom→tony | 删 tom、tony 可能丢失 | `facts=[{key:"name", value:"用户叫 tony"}]` → 按 `name` 覆盖旧记录 |

### 4.2 数据模型变更

`user_memory` 新增 `mem_key VARCHAR(50) NULL`：

- 非空时参与唯一约束 `uq_user_mem_key (user_id, mem_type, mem_key)`，保证同类主题唯一；
- 为空（`NULL`）表示无法归类的事实，回退到旧的 `content` 归一化去重；
- MySQL 唯一索引允许多个 `NULL`，故多条无 key 事实可共存。

```sql
ALTER TABLE user_memory ADD COLUMN mem_key VARCHAR(50) NULL;
-- 唯一约束在新建库由 init.sql 定义；已存在库通过应用启动迁移补齐索引
```

---

## 5. 抽取逻辑（`extractor.py`）

### 5.1 LLM 输出格式改为对象数组

```json
{
  "facts": [{"key": "name", "value": "用户叫 tony"}, {"key": "job", "value": "后端工程师"}],
  "preferences": [{"key": "style", "value": "偏好简洁回答"}],
  "to_forget": ["old_key_or_old_content"]
}
```

prompt 要求：

- `key` 用稳定英文短词（name / occupation / city / pref_*），同类信息用同一 key；
- `facts` 必须包含用户**最新**陈述（覆盖旧值）；
- `to_forget` 仅在用户明确要求遗忘时填写，按 key 或原文匹配删除。

### 5.2 upsert（核心）

```python
for mem_type, items in (("fact", facts), ("preference", prefs)):
    for item in items:
        key = item.get("key") or None          # 空串归一为 None
        content = item.get("value") or item.get("content")
        # 1) 优先按 (mem_type, mem_key) 命中
        dup = next((m for m in existing if m.mem_type == mem_type and m.mem_key == key), None)
        # 2) 无 key 时回退到 content 归一化命中（并回填 key）
        if not dup and not key:
            dup = next((m for m in existing if m.mem_type == mem_type
                        and not m.mem_key and _normalize(m.content) == _normalize(content)), None)
        if dup:
            dup.content = content
            dup.mem_key = key
            dup.importance = max(dup.importance, DEFAULT)
            dup.updated_at = now
        else:
            db.add(UserMemory(..., mem_key=key, content=content, ...))
```

### 5.3 forget（退化，按 key 优先）

```python
for f in to_forget:
    fk = f.get("key") if isinstance(f, dict) else None
    fv = (f.get("value") or f.get("content") or (f if isinstance(f, str) else ""))
    fv_norm = _normalize(fv)
    for m in list(existing):
        if (fk and m.mem_key == fk) or (fv_norm and (fv_norm == _normalize(m.content) or fv_norm in _normalize(m.content))):
            await db.delete(m)
```

---

## 6. 实现清单

| 文件 | 改动 |
|---|---|
| `db/init.sql` | `user_memory` 加 `mem_key` 列 + `uq_user_mem_key` 唯一索引（并清理原重复建表段） |
| `backend/app/db/models/memory.py` | 加 `mem_key` 字段 + `UniqueConstraint` |
| `backend/app/db/session.py` | `init_db()` 增加 `ALTER TABLE user_memory ADD COLUMN mem_key` 迁移（幂等） |
| `backend/app/core/memory/extractor.py` | 重写 prompt（对象数组输出）+ upsert（按 key 覆盖）+ forget（按 key 优先） |
| `backend/app/api/routes/memory.py` | list 返回增加 `mem_key` |
| `frontend/src/api/memory.ts` + `MemoryView.vue` | `MemoryItem` 增加 `mem_key` 并展示 |

---

## 7. 验证

1. 启动后端（`init_db` 自动补齐 `mem_key` 列与索引，日志可见 `Migrated: added user_memory.mem_key`）。
2. 对话：「我叫 tom」→ 记忆出现 `{key:"name", content:"用户叫 tom"}`。
3. 对话：「我叫 tony」→ 同 key 记录 `content` 更新为「用户叫 tony」，**无删除、无新增重复行**。
4. 管理页确认仅一条 name 记忆，内容为最新 tony。
5. 边界：无 key 的事实仍按 content 去重；`to_forget` 仅用户显式遗忘时触发。
