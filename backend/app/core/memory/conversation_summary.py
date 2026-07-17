"""对话级长期摘要记忆（P2-8）。

长对话若只拼最近几轮，会丢失早期关键信息并可能超出上下文窗口。
本模块把「已有摘要 + 本轮新对话」交给轻量 LLM 压缩成滚动摘要，
存于 ``conversations.summary`` 列，并在后续生成时注入 prompt 作为长期上下文。

- 触发：每 ``CONV_SUMMARY_TRIGGER_ROUNDS`` 轮后更新一次（best-effort，不阻塞主响应）。
- 降级：LLM 不可用 / 调用异常时保留旧摘要，不抛错。
"""
import logging
from typing import List, Optional

from sqlalchemy import select, func

from app.config.settings import settings
from app.db.models.conversation import Conversation
from app.db.models.message import Message, MessageRole

logger = logging.getLogger(__name__)

_SUMMARY_PROMPT = (
    "你是一个对话摘要助手。请把下面的【已有摘要】与【新对话】合并为一份"
    "简洁、信息密度高的中文摘要，保留用户偏好、关键事实、待办与未决问题，"
    "剔除寒暄与重复。长度控制在 {max_tokens} 字以内。只输出摘要本身，不要加任何解释或前缀。"
    "\n\n【已有摘要】\n{prev}\n\n【新对话】\n{new}"
)


async def get_conversation_summary(db, conversation_id: str) -> str:
    """读取对话已存摘要（无则返回空串）。"""
    try:
        result = await db.execute(
            select(Conversation.summary).where(Conversation.id == conversation_id)
        )
        return result.scalar_one_or_none() or ""
    except Exception as e:
        logger.warning(f"读取对话摘要失败: {e}")
        return ""


async def _fetch_recent_turns(db, conversation_id: str, limit: int = 12) -> str:
    """取最近若干条消息（用户+助手）拼接为文本。"""
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    msgs = list(reversed(result.scalars().all()))
    lines = []
    for m in msgs:
        if m.role in (MessageRole.user, MessageRole.assistant) and m.content:
            lines.append(f"{'用户' if m.role == MessageRole.user else '助手'}：{m.content}")
    return "\n".join(lines)


async def build_summary(previous: str, new_dialogue: str, model: str) -> str:
    """调用 LLM 合并摘要（异常时回退返回旧摘要）。"""
    if not new_dialogue.strip():
        return previous
    try:
        from litellm import acompletion

        prompt = _SUMMARY_PROMPT.format(
            max_tokens=settings.CONV_SUMMARY_MAX_TOKENS,
            prev=previous or "（无）",
            new=new_dialogue,
        )
        resp = await acompletion(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            api_key=settings.LITELLM_API_KEY,
            api_base=settings.LITELLM_API_BASE,
        )
        summary = (resp.choices[0].message.content or "").strip()
        return summary or previous
    except Exception as e:
        logger.warning(f"对话摘要生成失败，沿用旧摘要: {e}")
        return previous


async def update_conversation_summary(
    db, conversation_id: str, model: Optional[str] = None
) -> str:
    """合并并更新对话摘要，返回最新摘要。"""
    if not settings.CONV_SUMMARY_ENABLED:
        return ""
    model = model or settings.CONV_SUMMARY_MODEL
    try:
        prev = await get_conversation_summary(db, conversation_id)
        new_dialogue = await _fetch_recent_turns(db, conversation_id)
        summary = await build_summary(prev, new_dialogue, model)
        result = await db.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        )
        conv = result.scalar_one_or_none()
        if conv is not None:
            conv.summary = summary
            await db.commit()
        return summary
    except Exception as e:
        logger.warning(f"更新对话摘要失败: {e}")
        return ""


async def maybe_update_summary(db, conversation_id: str, model: Optional[str] = None) -> None:
    """按轮数阈值触发摘要更新（在 _save_and_log 后调用）。"""
    if not settings.CONV_SUMMARY_ENABLED:
        return
    try:
        n = await db.execute(
            select(func.count(Message.id)).where(
                Message.conversation_id == conversation_id,
                Message.role == MessageRole.user,
            )
        )
        rounds = n.scalar() or 0
        if rounds > 0 and rounds % settings.CONV_SUMMARY_TRIGGER_ROUNDS == 0:
            await update_conversation_summary(db, conversation_id, model)
    except Exception as e:
        logger.warning(f"摘要触发判断失败: {e}")
