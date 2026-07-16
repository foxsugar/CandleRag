"""对话业务逻辑"""
import logging
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.conversation import Conversation
from app.db.models.message import Message, MessageRole

logger = logging.getLogger(__name__)


class ConversationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, title: str = "新对话", kb_id: Optional[str] = None,
                     agent_config: Optional[dict] = None,
                     user_id: Optional[str] = None) -> Conversation:
        """创建新对话"""
        conversation = Conversation(
            id=str(uuid4()),
            title=title,
            kb_id=kb_id,
            agent_config=agent_config,
            user_id=user_id,
        )
        self.db.add(conversation)
        await self.db.commit()
        await self.db.refresh(conversation)
        logger.info(f"Created conversation: {conversation.id}")
        return conversation

    async def get_list(self, skip: int = 0, limit: int = 20,
                       user_id: Optional[str] = None) -> tuple[List[Conversation], int]:
        """获取对话列表（user_id 提供时仅返回该用户对话，实现多用户隔离）"""
        conditions = [Conversation.is_active == True]
        if user_id is not None:
            conditions.append(Conversation.user_id == user_id)
        query = (
            select(Conversation)
            .where(*conditions)
            .order_by(Conversation.updated_at.desc())
        )
        count_query = (
            select(func.count(Conversation.id))
            .where(*conditions)
        )

        total_result = await self.db.execute(count_query)
        total = total_result.scalar() or 0

        result = await self.db.execute(query.offset(skip).limit(limit))
        items = list(result.scalars().all())
        return items, total

    async def get_by_id(self, conv_id: str, user_id: Optional[str] = None) -> Optional[Conversation]:
        """获取对话详情（user_id 提供时校验归属，防越权访问）"""
        stmt = select(Conversation).where(Conversation.id == conv_id)
        if user_id is not None:
            stmt = stmt.where(Conversation.user_id == user_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def delete(self, conv_id: str, user_id: Optional[str] = None) -> bool:
        """删除对话（user_id 提供时仅删除本人对话）"""
        conv = await self.get_by_id(conv_id, user_id=user_id)
        if not conv:
            return False
        conv.is_active = False
        await self.db.commit()
        logger.info(f"Deleted conversation: {conv_id}")
        return True

    async def add_message(
        self,
        conversation_id: str,
        role: MessageRole,
        content: str,
        citations: Optional[list] = None,
        agent_trace: Optional[list] = None,
        tokens_input: int = 0,
        tokens_output: int = 0,
        latency_ms: int = 0,
        model_name: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> Message:
        """添加消息到对话"""
        message = Message(
            id=str(uuid4()),
            conversation_id=conversation_id,
            role=role,
            content=content,
            citations=citations,
            agent_trace=agent_trace,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            latency_ms=latency_ms,
            model_name=model_name,
            user_id=user_id,
        )
        self.db.add(message)

        # 更新对话统计
        conv = await self.get_by_id(conversation_id)
        if conv:
            conv.message_count += 1
            conv.token_count += tokens_input + tokens_output
            if conv.title == "新对话" and role == MessageRole.user:
                conv.title = content[:50] + ("..." if len(content) > 50 else "")

        await self.db.commit()
        await self.db.refresh(message)
        return message

    async def get_messages(self, conversation_id: str, user_id: Optional[str] = None) -> List[Message]:
        """获取对话的消息列表"""
        stmt = select(Message).where(Message.conversation_id == conversation_id)
        if user_id is not None:
            stmt = stmt.where(Message.user_id == user_id)
        stmt = stmt.order_by(Message.created_at.asc())
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_history_messages(
        self, conversation_id: str, limit: int = 10, user_id: Optional[str] = None
    ) -> List[dict]:
        """获取最近的对话历史（用于上下文）"""
        stmt = select(Message).where(Message.conversation_id == conversation_id)
        if user_id is not None:
            stmt = stmt.where(Message.user_id == user_id)
        stmt = stmt.order_by(Message.created_at.desc()).limit(limit)
        result = await self.db.execute(stmt)
        messages = list(reversed(result.scalars().all()))
        return [
            {"role": m.role.value, "content": m.content or ""}
            for m in messages
        ]
