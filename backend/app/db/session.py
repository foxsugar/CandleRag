from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool
from sqlalchemy import text

from app.config.settings import settings
import logging

logger = logging.getLogger(__name__)

async_engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    poolclass=NullPool,  # 开发环境禁用连接池，避免与 PyCharm 调试器的事件循环冲突
)

async_session = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass




async def init_db():
    from app.db.models import Base
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # 迁移：新增 sentence_embeddings 列。create_all 仅建表、不会给已存在的表加列，
    # 因此对已部署库需显式 ALTER；列已存在（MySQL 错误 1060）时静默忽略。
    async with async_engine.begin() as conn:
        try:
            await conn.execute(
                text("ALTER TABLE document_chunks ADD COLUMN sentence_embeddings JSON NULL")
            )
            logger.info("Migrated: added document_chunks.sentence_embeddings")
        except Exception as e:  # 列已存在等
            logger.debug(f"Skip sentence_embeddings migration: {e}")

    # 迁移：conversations / messages 增加 user_id（绑定用户、实现多用户隔离）
    for _tbl, _col in (("conversations", "user_id"), ("messages", "user_id")):
        async with async_engine.begin() as conn:
            try:
                await conn.execute(
                    text(f"ALTER TABLE {_tbl} ADD COLUMN {_col} VARCHAR(20) NULL")
                )
                logger.info(f"Migrated: added {_tbl}.{_col}")
            except Exception as e:
                logger.debug(f"Skip {_tbl}.{_col} migration: {e}")

    # 迁移：user_memory 增加 mem_key（主题键，用于同类事实确定性覆盖）
    async with async_engine.begin() as conn:
        try:
            await conn.execute(
                text("ALTER TABLE user_memory ADD COLUMN mem_key VARCHAR(50) NULL")
            )
            logger.info("Migrated: added user_memory.mem_key")
        except Exception as e:  # 列已存在（1060）等
            logger.debug(f"Skip user_memory.mem_key migration: {e}")
        # 唯一索引：同类主题在同一用户下唯一；已存在则忽略
        try:
            await conn.execute(
                text("CREATE UNIQUE INDEX uq_user_mem_key "
                     "ON user_memory (user_id, mem_type, mem_key)")
            )
            logger.info("Migrated: added user_memory.uq_user_mem_key")
        except Exception as e:  # 索引已存在（1061）等
            logger.debug(f"Skip user_memory.uq_user_mem_key migration: {e}")

    # 迁移：documents 增加 is_flagged（L4 可疑文档下架标记）
    async with async_engine.begin() as conn:
        try:
            await conn.execute(
                text("ALTER TABLE documents ADD COLUMN is_flagged TINYINT(1) NOT NULL DEFAULT 0")
            )
            logger.info("Migrated: added documents.is_flagged")
        except Exception as e:  # 列已存在（1060）等
            logger.debug(f"Skip documents.is_flagged migration: {e}")
