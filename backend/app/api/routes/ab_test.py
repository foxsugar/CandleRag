"""A/B 测试框架 API（Phase 5: 高级演进）

提供实验与变体的 CRUD、流量分配（稳定哈希）、事件上报与结果聚合。
Chat 接口会在实验激活时调用 resolve_variant 以决定本次回答使用的模型/策略。
"""
import hashlib
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user, require_user
from app.db.models.ab_test import (
    ABExperiment, ABVariant, ABAssignment, ABEvent, ExperimentStatus,
)
from app.db.models.knowledge import KnowledgeBase
from app.schemas.ab_test import (
    ExperimentCreate, ExperimentUpdate, ExperimentResponse, VariantResponse,
    VariantConfig, VariantCreate, ABEventCreate, ABEventResponse, ExperimentResult, VariantStat,
)

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_user)])


# ========== 内部工具：变体解析与分配 ==========

def _hash_bucket(experiment_id: str, bucket_key: str) -> int:
    """稳定哈希：同一 (experiment, bucket) 始终得到相同 0-99 的值"""
    h = hashlib.sha256(f"{experiment_id}:{bucket_key}".encode()).hexdigest()
    return int(h[:8], 16) % 100


def _variant_response(v: ABVariant) -> VariantResponse:
    return VariantResponse(
        id=v.id,
        experiment_id=v.experiment_id,
        name=v.name,
        description=v.description,
        is_control=v.is_control,
        traffic_weight=v.traffic_weight,
        config=VariantConfig(**v.config),
        created_at=v.created_at.isoformat() if v.created_at else "",
        updated_at=v.updated_at.isoformat() if v.updated_at else "",
    )


def _experiment_response(exp: ABExperiment, variants: list[ABVariant]) -> ExperimentResponse:
    return ExperimentResponse(
        id=exp.id,
        name=exp.name,
        description=exp.description,
        kb_id=exp.kb_id,
        status=exp.status.value if isinstance(exp.status, ExperimentStatus) else exp.status,
        traffic_allocation=exp.traffic_allocation,
        metric=exp.metric,
        variants=[_variant_response(v) for v in variants],
        created_at=exp.created_at.isoformat() if exp.created_at else "",
        updated_at=exp.updated_at.isoformat() if exp.updated_at else "",
    )


async def resolve_variant(
    db: AsyncSession,
    kb_id: Optional[str],
    bucket_key: str,
) -> Optional[tuple[ABExperiment, ABVariant]]:
    """为一次请求解析应命中的实验变体（无则返回 None）

    规则：
    1. 找到与 kb_id 匹配且 status=active 的实验（优先 kb 级，其次全局实验 kb_id=None）
    2. 按 traffic_allocation 决定是否进入实验
    3. 进入后按变体权重稳定分配（同 bucket 恒定命中同一变体）
    """
    stmt = select(ABExperiment).where(ABExperiment.status == ExperimentStatus.active)
    if kb_id:
        stmt = stmt.where((ABExperiment.kb_id == kb_id) | (ABExperiment.kb_id.is_(None)))
    else:
        stmt = stmt.where(ABExperiment.kb_id.is_(None))
    exps = (await db.execute(stmt)).scalars().all()
    if not exps:
        return None

    for exp in exps:
        # 流量闸门
        bucket = _hash_bucket(exp.id, bucket_key)
        if bucket >= exp.traffic_allocation:
            continue

        variants = (await db.execute(
            select(ABVariant).where(ABVariant.experiment_id == exp.id)
        )).scalars().all()
        if not variants:
            continue

        # 稳定分配：在分配窗口内再按权重选变体
        total_weight = sum(v.traffic_weight for v in variants) or 1
        pick = _hash_bucket(exp.id + ":w", bucket_key) % total_weight
        acc = 0
        chosen = variants[0]
        for v in variants:
            acc += v.traffic_weight
            if pick < acc:
                chosen = v
                break

        # 记录分配
        existing = (await db.execute(
            select(ABAssignment).where(
                ABAssignment.experiment_id == exp.id,
                ABAssignment.bucket_key == bucket_key,
            )
        )).scalar_one_or_none()
        if not existing:
            db.add(ABAssignment(
                experiment_id=exp.id, variant_id=chosen.id, bucket_key=bucket_key
            ))
            await db.commit()
        return exp, chosen
    return None


# ========== 实验 CRUD ==========

@router.post("/experiments", response_model=ExperimentResponse)
async def create_experiment(
    data: ExperimentCreate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    if data.kb_id:
        kb = (await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == data.kb_id))).scalar_one_or_none()
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    exp = ABExperiment(
        name=data.name,
        description=data.description,
        kb_id=data.kb_id,
        status=ExperimentStatus.draft,
        traffic_allocation=data.traffic_allocation,
        metric=data.metric,
    )
    db.add(exp)
    await db.flush()

    for idx, vc in enumerate(data.variants):
        db.add(ABVariant(
            experiment_id=exp.id,
            name=vc.name,
            description=vc.description,
            is_control=vc.is_control if idx != 0 else (vc.is_control or False),
            traffic_weight=vc.traffic_weight,
            config=vc.config.model_dump(),
        ))
    # 确保至少一个 control
    if not any(v.is_control for v in data.variants):
        first = (await db.execute(
            select(ABVariant).where(ABVariant.experiment_id == exp.id).order_by(ABVariant.created_at)
        )).scalars().first()
        if first:
            first.is_control = True

    await db.commit()
    variants = (await db.execute(select(ABVariant).where(ABVariant.experiment_id == exp.id))).scalars().all()
    return _experiment_response(exp, variants)


@router.get("/experiments", response_model=list[ExperimentResponse])
async def list_experiments(
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    exps = (await db.execute(select(ABExperiment).order_by(ABExperiment.created_at.desc()))).scalars().all()
    out = []
    for exp in exps:
        variants = (await db.execute(
            select(ABVariant).where(ABVariant.experiment_id == exp.id)
        )).scalars().all()
        out.append(_experiment_response(exp, variants))
    return out


@router.get("/experiments/{experiment_id}", response_model=ExperimentResponse)
async def get_experiment(
    experiment_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    exp = (await db.execute(select(ABExperiment).where(ABExperiment.id == experiment_id))).scalar_one_or_none()
    if not exp:
        raise HTTPException(status_code=404, detail="实验不存在")
    variants = (await db.execute(select(ABVariant).where(ABVariant.experiment_id == exp.id))).scalars().all()
    return _experiment_response(exp, variants)


@router.put("/experiments/{experiment_id}", response_model=ExperimentResponse)
async def update_experiment(
    experiment_id: str,
    data: ExperimentUpdate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    exp = (await db.execute(select(ABExperiment).where(ABExperiment.id == experiment_id))).scalar_one_or_none()
    if not exp:
        raise HTTPException(status_code=404, detail="实验不存在")
    update = data.model_dump(exclude_unset=True)
    for k, val in update.items():
        if k == "status":
            val = ExperimentStatus(val)
        setattr(exp, k, val)
    await db.commit()
    variants = (await db.execute(select(ABVariant).where(ABVariant.experiment_id == exp.id))).scalars().all()
    return _experiment_response(exp, variants)


@router.delete("/experiments/{experiment_id}")
async def delete_experiment(
    experiment_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    exp = (await db.execute(select(ABExperiment).where(ABExperiment.id == experiment_id))).scalar_one_or_none()
    if not exp:
        raise HTTPException(status_code=404, detail="实验不存在")
    await db.delete(exp)
    await db.commit()
    return {"message": "实验已删除"}


# ========== 变体 CRUD ==========

@router.post("/experiments/{experiment_id}/variants", response_model=VariantResponse)
async def add_variant(
    experiment_id: str,
    data: VariantCreate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    exp = (await db.execute(select(ABExperiment).where(ABExperiment.id == experiment_id))).scalar_one_or_none()
    if not exp:
        raise HTTPException(status_code=404, detail="实验不存在")
    v = ABVariant(
        experiment_id=experiment_id,
        name=data.name,
        description=data.description,
        is_control=data.is_control,
        traffic_weight=data.traffic_weight,
        config=data.config.model_dump(),
    )
    db.add(v)
    await db.commit()
    await db.refresh(v)
    return _variant_response(v)


@router.delete("/experiments/{experiment_id}/variants/{variant_id}")
async def delete_variant(
    experiment_id: str,
    variant_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    v = (await db.execute(
        select(ABVariant).where(ABVariant.id == variant_id, ABVariant.experiment_id == experiment_id)
    )).scalar_one_or_none()
    if not v:
        raise HTTPException(status_code=404, detail="变体不存在")
    await db.delete(v)
    await db.commit()
    return {"message": "变体已删除"}


# ========== 事件上报与结果 ==========

@router.post("/events", response_model=ABEventResponse)
async def log_event(
    data: ABEventCreate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    ev = ABEvent(
        experiment_id=data.experiment_id,
        variant_id=data.variant_id,
        event_type=data.event_type,
        message_id=data.message_id,
        conversation_id=data.conversation_id,
        latency_ms=data.latency_ms,
        tokens_input=data.tokens_input,
        tokens_output=data.tokens_output,
        score=data.score,
        event_metadata=data.metadata,
    )
    db.add(ev)
    await db.commit()
    await db.refresh(ev)
    return ABEventResponse(
        id=ev.id,
        experiment_id=ev.experiment_id,
        variant_id=ev.variant_id,
        event_type=ev.event_type,
        latency_ms=ev.latency_ms,
        tokens_input=ev.tokens_input,
        tokens_output=ev.tokens_output,
        score=ev.score,
        created_at=ev.created_at.isoformat() if ev.created_at else "",
    )


@router.get("/experiments/{experiment_id}/results", response_model=ExperimentResult)
async def experiment_results(
    experiment_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    exp = (await db.execute(select(ABExperiment).where(ABExperiment.id == experiment_id))).scalar_one_or_none()
    if not exp:
        raise HTTPException(status_code=404, detail="实验不存在")
    variants = (await db.execute(select(ABVariant).where(ABVariant.experiment_id == experiment_id))).scalars().all()

    stats = []
    for v in variants:
        assign_count = (await db.execute(
            select(func.count(ABAssignment.id)).where(ABAssignment.variant_id == v.id)
        )).scalar() or 0
        events = (await db.execute(
            select(ABEvent).where(ABEvent.variant_id == v.id)
        )).scalars().all()
        resp_events = [e for e in events if e.event_type == "response"]
        lat = [e.latency_ms for e in resp_events]
        tok = [e.tokens_output for e in resp_events]
        scores = [e.score for e in events if e.score is not None]
        fb_pos = sum(1 for e in events if e.event_type == "feedback" and (e.event_metadata or {}).get("rating") == "positive")
        fb_neg = sum(1 for e in events if e.event_type == "feedback" and (e.event_metadata or {}).get("rating") == "negative")
        stats.append(VariantStat(
            variant_id=v.id,
            name=v.name,
            is_control=v.is_control,
            assignments=assign_count,
            responses=len(resp_events),
            avg_latency_ms=round(sum(lat) / len(lat), 1) if lat else 0.0,
            avg_tokens_output=round(sum(tok) / len(tok), 1) if tok else 0.0,
            avg_score=round(sum(scores) / len(scores), 3) if scores else None,
            feedback_positive=fb_pos,
            feedback_negative=fb_neg,
        ))

    return ExperimentResult(
        experiment_id=exp.id,
        name=exp.name,
        status=exp.status.value if isinstance(exp.status, ExperimentStatus) else exp.status,
        metric=exp.metric,
        variants=stats,
    )
