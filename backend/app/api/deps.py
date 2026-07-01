from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import async_session
from app.db.vector_store import get_vector_store as _get_vector_store, VectorStoreManager


async def get_db():
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


def get_vector_store() -> VectorStoreManager:
    return _get_vector_store()
