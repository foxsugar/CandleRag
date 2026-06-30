from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session as _get_db_session
from app.db.vector_store import get_vector_store as _get_vector_store, VectorStoreManager


async def get_db() -> AsyncSession:
    async for session in _get_db_session():
        yield session


def get_vector_store() -> VectorStoreManager:
    return _get_vector_store()
