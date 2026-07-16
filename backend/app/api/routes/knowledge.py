"""知识库 CRUD API"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_vector_store, require_user
from app.db.vector_store import VectorStoreManager
from app.schemas.knowledge import KnowledgeCreate, KnowledgeUpdate, KnowledgeResponse
from app.services.knowledge_service import KnowledgeService

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_user)])


def _kb_to_response(kb) -> KnowledgeResponse:
    """将 ORM 模型转为 Pydantic 响应"""
    return KnowledgeResponse(
        id=kb.id,
        name=kb.name,
        description=kb.description,
        embedding_model=kb.embedding_model,
        chunk_strategy=kb.chunk_strategy,
        chroma_collection=kb.chroma_collection,
        vector_dimension=kb.vector_dimension,
        is_active=kb.is_active,
        created_at=kb.created_at.isoformat() if kb.created_at else "",
        updated_at=kb.updated_at.isoformat() if kb.updated_at else "",
    )


@router.get("", response_model=dict)
async def list_knowledge_bases(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """获取知识库列表"""
    service = KnowledgeService(db, vector_store)
    items, total = await service.get_list(skip=skip, limit=limit)
    return {
        "items": [_kb_to_response(kb) for kb in items],
        "total": total,
    }


@router.post("", response_model=KnowledgeResponse, status_code=201)
async def create_knowledge_base(
    data: KnowledgeCreate,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """创建知识库"""
    service = KnowledgeService(db, vector_store)
    kb = await service.create(data)
    return _kb_to_response(kb)


@router.get("/{kb_id}", response_model=KnowledgeResponse)
async def get_knowledge_base(
    kb_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """获取知识库详情"""
    service = KnowledgeService(db, vector_store)
    kb = await service.get_by_id(kb_id)
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return _kb_to_response(kb)


@router.put("/{kb_id}", response_model=KnowledgeResponse)
async def update_knowledge_base(
    kb_id: str,
    data: KnowledgeUpdate,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """更新知识库"""
    service = KnowledgeService(db, vector_store)
    kb = await service.update(kb_id, data)
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return _kb_to_response(kb)


@router.delete("/{kb_id}")
async def delete_knowledge_base(
    kb_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """删除知识库（含 Chroma 集合）"""
    service = KnowledgeService(db, vector_store)
    success = await service.delete(kb_id)
    if not success:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return {"message": "知识库已删除"}
