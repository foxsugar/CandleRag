"""知识库标注 API (Phase 4: 知识库测试与标注)"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user, require_user
from app.db.models.feedback import KnowledgeAnnotation
from app.db.models.knowledge import KnowledgeBase
from app.db.models.user import User
from app.schemas.auth import AnnotationCreate, AnnotationUpdate, AnnotationResponse

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_user)])


@router.post("/annotations", response_model=AnnotationResponse, status_code=201)
async def create_annotation(
    data: AnnotationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    """创建知识库标注问题"""
    # 验证知识库存在
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == data.kb_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="知识库不存在")

    annotation = KnowledgeAnnotation(
        kb_id=data.kb_id,
        user_id=current_user.id if current_user else None,
        question=data.question,
        expected_answer=data.expected_answer,
    )
    db.add(annotation)
    await db.commit()
    await db.refresh(annotation)

    return _annotation_to_response(annotation)


@router.get("/annotations", response_model=dict)
async def list_annotations(
    kb_id: str | None = None,
    skip: int = 0,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
):
    """获取标注列表"""
    query = select(KnowledgeAnnotation)
    if kb_id:
        query = query.where(KnowledgeAnnotation.kb_id == kb_id)
    query = query.order_by(KnowledgeAnnotation.created_at.desc()).offset(skip).limit(limit)

    result = await db.execute(query)
    items = result.scalars().all()

    # 总数
    count_query = select(func.count(KnowledgeAnnotation.id))
    if kb_id:
        count_query = count_query.where(KnowledgeAnnotation.kb_id == kb_id)
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    return {
        "items": [_annotation_to_response(a) for a in items],
        "total": total,
    }


@router.get("/annotations/{annotation_id}", response_model=AnnotationResponse)
async def get_annotation(annotation_id: str, db: AsyncSession = Depends(get_db)):
    """获取标注详情"""
    result = await db.execute(
        select(KnowledgeAnnotation).where(KnowledgeAnnotation.id == annotation_id)
    )
    annotation = result.scalar_one_or_none()
    if not annotation:
        raise HTTPException(status_code=404, detail="标注不存在")
    return _annotation_to_response(annotation)


@router.put("/annotations/{annotation_id}", response_model=AnnotationResponse)
async def update_annotation(
    annotation_id: str,
    data: AnnotationUpdate,
    db: AsyncSession = Depends(get_db),
):
    """更新标注（填写实际答案、评分等）"""
    result = await db.execute(
        select(KnowledgeAnnotation).where(KnowledgeAnnotation.id == annotation_id)
    )
    annotation = result.scalar_one_or_none()
    if not annotation:
        raise HTTPException(status_code=404, detail="标注不存在")

    if data.actual_answer is not None:
        annotation.actual_answer = data.actual_answer
    if data.retrieved_chunks is not None:
        annotation.retrieved_chunks = data.retrieved_chunks
    if data.relevance_score is not None:
        annotation.relevance_score = data.relevance_score
    if data.is_approved is not None:
        annotation.is_approved = data.is_approved
    if data.notes is not None:
        annotation.notes = data.notes

    await db.commit()
    await db.refresh(annotation)
    return _annotation_to_response(annotation)


@router.delete("/annotations/{annotation_id}")
async def delete_annotation(annotation_id: str, db: AsyncSession = Depends(get_db)):
    """删除标注"""
    result = await db.execute(
        select(KnowledgeAnnotation).where(KnowledgeAnnotation.id == annotation_id)
    )
    annotation = result.scalar_one_or_none()
    if not annotation:
        raise HTTPException(status_code=404, detail="标注不存在")
    await db.delete(annotation)
    await db.commit()
    return {"message": "标注已删除"}


@router.get("/annotations/stats/{kb_id}", response_model=dict)
async def get_annotation_stats(kb_id: str, db: AsyncSession = Depends(get_db)):
    """获取知识库标注统计"""
    # 标注总数
    result = await db.execute(
        select(func.count(KnowledgeAnnotation.id))
        .where(KnowledgeAnnotation.kb_id == kb_id)
    )
    total = result.scalar() or 0

    # 已审批数
    result = await db.execute(
        select(func.count(KnowledgeAnnotation.id))
        .where(
            KnowledgeAnnotation.kb_id == kb_id,
            KnowledgeAnnotation.is_approved.isnot(None),
        )
    )
    approved = result.scalar() or 0

    # 平均评分
    result = await db.execute(
        select(func.avg(KnowledgeAnnotation.relevance_score))
        .where(
            KnowledgeAnnotation.kb_id == kb_id,
            KnowledgeAnnotation.relevance_score.isnot(None),
        )
    )
    avg_score = round(float(result.scalar() or 0.0), 2)

    return {
        "total_annotations": total,
        "approved_count": approved,
        "pending_count": total - approved,
        "average_relevance_score": avg_score,
    }


def _annotation_to_response(a: KnowledgeAnnotation) -> AnnotationResponse:
    return AnnotationResponse(
        id=a.id,
        kb_id=a.kb_id,
        question=a.question,
        expected_answer=a.expected_answer,
        actual_answer=a.actual_answer,
        retrieved_chunks=a.retrieved_chunks,
        relevance_score=a.relevance_score,
        is_approved=a.is_approved,
        notes=a.notes,
        created_at=a.created_at.isoformat() if a.created_at else "",
        updated_at=a.updated_at.isoformat() if a.updated_at else "",
    )
