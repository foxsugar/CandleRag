"""用户记忆抽取 Celery 任务

对话落库后异步触发：从最近对话抽取用户事实/偏好并存储。
"""
import asyncio
import logging

from app.tasks.celery_app import celery_app
from app.db.session import async_session
from app.db.models.user import User
from app.config.settings import settings

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=10, name="extract_memory")
def extract_memory(self, user_id: str, conversation_id: str):
    async def _run():
        async with async_session() as db:
            # 二次校验开关（防止任务入队后用户中途关闭）
            user = await db.get(User, user_id)
            if user is None or not user.memory_enabled:
                logger.info(f"记忆抽取跳过：用户 {user_id} 未开启记忆")
                return
            from app.core.memory.extractor import extract_and_store
            result = await extract_and_store(db, user_id, conversation_id)
            logger.info(f"记忆抽取完成 user={user_id} {result}")

    try:
        asyncio.run(_run())
    except Exception as e:
        logger.error(f"记忆抽取任务失败 user={user_id}: {e}")
        raise self.retry(exc=e)
