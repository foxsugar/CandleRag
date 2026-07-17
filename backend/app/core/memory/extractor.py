"""用户记忆抽取与合并（User Memory Extractor）

每轮对话后异步调用轻量模型（百炼 qwen-turbo）从对话中抽取用户事实/偏好，
并与已有记忆做去重合并（upsert）。同时提供对话前检索注入能力。
"""
import json
import logging
import re
from datetime import datetime
from typing import Optional

from sqlalchemy import select, or_

from app.config.settings import settings
from app.db.models.memory import UserMemory

logger = logging.getLogger(__name__)


EXTRACT_PROMPT = """你是一个用户记忆抽取助手。请从对话中抽取关于用户的稳定信息。
只抽取明确提及、跨会话仍有价值的内容，不要抽取一次性闲聊或临时上下文。

输入：最近若干轮对话 + 该用户已有记忆摘要。
输出 JSON：
{
  "facts": [{"key": "name", "value": "用户叫 tony"}, {"key": "job", "value": "后端工程师"}],
  "preferences": [{"key": "style", "value": "偏好简洁回答"}],
  "to_forget": ["name"]
}
规则：
- facts：客观事实（身份、技能、环境、约束、长期目标）。务必包含用户【最新】明确陈述的事实，即使它推翻了旧记忆（例如用户先说叫 tom 后说叫 tony，则 facts 应含 {"key":"name","value":"用户叫 tony"}）。
- preferences：用户表达出的偏好（回答格式、详略、语气、工具）。
- key：给每条事实/偏好一个【稳定英文短键】用于归类（如 name / occupation / city / pref_language / pref_style）。同类信息务必用同一 key，以便新值覆盖旧值；无法归类时 key 可省略或为空字符串。
- value：该记忆的正文（自然语言描述）。
- to_forget：仅当用户明确要求"忘记/删除"某条记忆时填写，写该记忆的 key 或原文；正常的信息更新不要填（更新走 facts 覆盖，不要删除）。
- 没有可抽取的返回空数组（facts/preferences 为空数组，to_forget 省略或空数组）
只返回 JSON，不要包含 markdown 代码块。"""


async def _call_llm_json(messages: list[dict], model: Optional[str] = None):
    from litellm import acompletion

    kwargs = {
        "model": model or settings.MEMORY_LLM_MODEL,
        "messages": messages,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "api_key": settings.LITELLM_API_KEY,
        "api_base": settings.LITELLM_API_BASE,
    }
    resp = await acompletion(**kwargs)
    raw = (resp.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        lines = raw.split("\n")
        raw = "\n".join(lines[1:-1] if len(lines) > 2 else lines)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"(\{.*\}|\[.*\])", raw, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass
        logger.warning(f"记忆抽取 JSON 解析失败: {raw[:200]}")
        return {}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


async def extract_and_store(db, user_id: str, conversation_id: str) -> dict:
    """读取最近对话 + 已有记忆 → 抽取 → upsert/forget。返回统计。"""
    from app.db.models.message import Message, MessageRole

    # 1. 取最近 N 轮消息
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.user_id == user_id)
        .order_by(Message.created_at.desc())
        .limit(settings.MEMORY_RECENT_TURNS * 2)
    )
    msgs = list(reversed(result.scalars().all()))
    if not msgs:
        return {"extracted": 0, "stored": 0, "forgot": 0}

    dialogue = "\n".join(
        f"{'用户' if m.role == MessageRole.user else '助手'}: {m.content}" for m in msgs
    )

    # 2. 取已有记忆摘要
    existing = await db.execute(select(UserMemory).where(UserMemory.user_id == user_id))
    existing_items = existing.scalars().all()
    existing_summary = "\n".join(
        f"- （{m.mem_type}）{m.content}" for m in existing_items
    ) or "（暂无）"

    # 3. 抽取
    messages = [
        {"role": "system", "content": EXTRACT_PROMPT},
        {"role": "user", "content": f"已有记忆：\n{existing_summary}\n\n最近对话：\n{dialogue}"},
    ]
    try:
        extracted = await _call_llm_json(messages)
    except Exception as e:
        logger.error(f"记忆抽取调用失败: {e}")
        return {"extracted": 0, "stored": 0, "forgot": 0}

    facts = extracted.get("facts", []) or []
    prefs = extracted.get("preferences", []) or []
    to_forget = extracted.get("to_forget", []) or []

    stored = 0
    # 4. upsert（按 mem_key 确定性覆盖；无 key 时回退 content 归一化去重）
    for mem_type, items in (("fact", facts), ("preference", prefs)):
        for item in items:
            # 兼容两种格式：对象 {"key","value"} 或纯字符串
            if isinstance(item, dict):
                raw_key = item.get("key")
                content = item.get("value") or item.get("content")
            else:
                raw_key = None
                content = item
            if not content or not isinstance(content, str):
                continue
            content = content.strip()
            if not content:
                continue
            key = (raw_key or "").strip() or None  # 空串归一为 None
            norm = _normalize(content)

            # 优先按 (mem_type, mem_key) 命中
            dup = next(
                (m for m in existing_items
                 if m.mem_type == mem_type and m.mem_key == key),
                None,
            )
            # 无 key 时回退到 content 归一化命中（并回填 key）
            if not dup and not key:
                dup = next(
                    (m for m in existing_items
                     if m.mem_type == mem_type and not m.mem_key and _normalize(m.content) == norm),
                    None,
                )
            if dup:
                dup.content = content
                dup.mem_key = key
                dup.importance = max(dup.importance, settings.MEMORY_DEFAULT_IMPORTANCE)
                dup.updated_at = datetime.now()
            else:
                db.add(UserMemory(
                    user_id=user_id,
                    mem_type=mem_type,
                    mem_key=key,
                    content=content,
                    importance=settings.MEMORY_DEFAULT_IMPORTANCE,
                    source="extracted",
                ))
                stored += 1

    # 5. forget（仅在用户显式遗忘时；优先按 key 匹配，回退原文子串匹配）
    forgot = 0
    for f in to_forget:
        if isinstance(f, dict):
            fk = (f.get("key") or "").strip() or None
            fv = f.get("value") or f.get("content") or ""
        else:
            fk = None
            fv = f
        if not fv and not fk:
            continue
        fv = fv if isinstance(fv, str) else ""
        fv_norm = _normalize(fv)
        if fv_norm and len(fv_norm) < 4:  # 过短串易误删，跳过
            logger.warning(f"to_forget 过短已忽略: {fv!r}")
            continue
        for m in list(existing_items):
            mn = _normalize(m.content)
            if (fk and m.mem_key == fk) or (fv_norm and (fv_norm == mn or fv_norm in mn)):
                await db.delete(m)
                forgot += 1

    await db.commit()
    return {"extracted": len(facts) + len(prefs), "stored": stored, "forgot": forgot}


async def build_memory_block(db, user_id: str, top_k: Optional[int] = None) -> str:
    """检索该用户 top-k 记忆，构造注入 prompt 的文本块（并更新命中统计）。"""
    top_k = top_k or settings.MEMORY_INJECT_TOP_K
    now = datetime.now()
    result = await db.execute(
        select(UserMemory)
        .where(
            UserMemory.user_id == user_id,
            or_(UserMemory.expires_at.is_(None), UserMemory.expires_at > now),
        )
        .order_by(UserMemory.importance.desc())
        .limit(top_k)
    )
    items = result.scalars().all()
    if not items:
        return ""

    lines = []
    for m in items:
        label = "事实" if m.mem_type == "fact" else "偏好"
        lines.append(f"- （{label}）{m.content}")
        m.hit_count += 1
        m.last_used_at = now
    await db.commit()
    return "【用户记忆】\n" + "\n".join(lines)
