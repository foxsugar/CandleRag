"""RAG 评测 API（Phase 5: ragas）

提供：
- 测试集（dataset）与用例（case）的增删查
- 从知识库文档自动出题
- 触发评测运行（Celery 异步）并查询结果与导出
"""
import csv
import io
import logging
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user, require_user
from app.db.models.evaluation import (
    EvaluationDataset,
    EvaluationCase,
    EvaluationRun,
    EvaluationResult,
    RunStatus,
)
from app.db.models.knowledge import KnowledgeBase
from app.schemas.evaluation import (
    EvaluationDatasetCreate,
    EvaluationCaseCreate,
    EvaluationCaseResponse,
    EvaluationDatasetResponse,
    EvaluationDatasetDetail,
    GenerateCasesRequest,
    RunEvaluationRequest,
    EvaluationRunResponse,
    EvaluationResultResponse,
)
from app.core.evaluation.runner import generate_test_cases
from app.tasks.evaluation_task import run_evaluation
from app.config.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_user)])


def _iso(dt) -> Optional[str]:
    return dt.isoformat() if dt else None


# ── 测试集 CRUD ─────────────────────────────────────────────────
@router.post("/datasets", response_model=EvaluationDatasetResponse)
async def create_dataset(
    data: EvaluationDatasetCreate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    if data.kb_id:
        kb = (
            await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == data.kb_id))
        ).scalar_one_or_none()
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")
    ds = EvaluationDataset(
        name=data.name,
        description=data.description,
        kb_id=data.kb_id,
        case_count=0,
    )
    db.add(ds)
    await db.commit()
    await db.refresh(ds)
    return _dataset_to_resp(ds)


@router.get("/datasets", response_model=List[EvaluationDatasetResponse])
async def list_datasets(
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    rows = (
        await db.execute(select(EvaluationDataset).order_by(EvaluationDataset.created_at.desc()))
    ).scalars().all()
    return [_dataset_to_resp(d) for d in rows]


@router.get("/datasets/{dataset_id}", response_model=EvaluationDatasetDetail)
async def get_dataset(
    dataset_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    ds = (
        await db.execute(select(EvaluationDataset).where(EvaluationDataset.id == dataset_id))
    ).scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="测试集不存在")
    cases = (
        await db.execute(
            select(EvaluationCase)
            .where(EvaluationCase.dataset_id == dataset_id)
            .order_by(EvaluationCase.created_at.asc())
        )
    ).scalars().all()
    resp = _dataset_to_resp(ds)
    return EvaluationDatasetDetail(
        **resp.model_dump(),
        cases=[_case_to_resp(c) for c in cases],
    )


@router.delete("/datasets/{dataset_id}")
async def delete_dataset(
    dataset_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    ds = (
        await db.execute(select(EvaluationDataset).where(EvaluationDataset.id == dataset_id))
    ).scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="测试集不存在")
    await db.delete(ds)
    await db.commit()
    return {"message": "测试集已删除"}


# ── 用例 CRUD ───────────────────────────────────────────────────
@router.post("/datasets/{dataset_id}/cases", response_model=List[EvaluationCaseResponse])
async def add_cases(
    dataset_id: str,
    payload: List[EvaluationCaseCreate],
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    ds = (
        await db.execute(select(EvaluationDataset).where(EvaluationDataset.id == dataset_id))
    ).scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="测试集不存在")
    created = []
    for item in payload:
        c = EvaluationCase(
            dataset_id=dataset_id,
            question=item.question,
            reference=item.reference,
            source="manual",
        )
        db.add(c)
        created.append(c)
    ds.case_count = (ds.case_count or 0) + len(created)
    await db.commit()
    for c in created:
        await db.refresh(c)
    return [_case_to_resp(c) for c in created]


@router.delete("/datasets/{dataset_id}/cases/{case_id}")
async def delete_case(
    dataset_id: str,
    case_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    case = (
        await db.execute(
            select(EvaluationCase).where(
                EvaluationCase.id == case_id,
                EvaluationCase.dataset_id == dataset_id,
            )
        )
    ).scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=404, detail="用例不存在")
    await db.delete(case)
    ds = (
        await db.execute(select(EvaluationDataset).where(EvaluationDataset.id == dataset_id))
    ).scalar_one_or_none()
    if ds and ds.case_count > 0:
        ds.case_count -= 1
    await db.commit()
    return {"message": "用例已删除"}


# ── 从知识库自动出题 ────────────────────────────────────────────
@router.post("/datasets/{dataset_id}/generate", response_model=EvaluationDatasetDetail)
async def generate_cases(
    dataset_id: str,
    req: GenerateCasesRequest,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    ds = (
        await db.execute(select(EvaluationDataset).where(EvaluationDataset.id == dataset_id))
    ).scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="测试集不存在")
    if not ds.kb_id:
        raise HTTPException(status_code=400, detail="该测试集未关联知识库，无法自动出题")

    kb = (
        await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == ds.kb_id))
    ).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="关联知识库不存在")

    cases = await generate_test_cases(db, kb, req.num_cases, req.sample)
    if not cases:
        raise HTTPException(status_code=400, detail="知识库暂无文档分片，无法出题")

    for c in cases:
        db.add(EvaluationCase(
            dataset_id=dataset_id,
            question=c["question"],
            reference=c["reference"],
            source=c["source"],
        ))
    ds.case_count = (ds.case_count or 0) + len(cases)
    await db.commit()

    # 重新读取返回完整详情
    refreshed = (
        await db.execute(select(EvaluationCase).where(EvaluationCase.dataset_id == dataset_id))
    ).scalars().all()
    resp = _dataset_to_resp(ds)
    return EvaluationDatasetDetail(
        **resp.model_dump(),
        cases=[_case_to_resp(c) for c in refreshed],
    )


# ── 评测运行 ────────────────────────────────────────────────────
@router.post("/runs", response_model=EvaluationRunResponse)
async def create_run(
    req: RunEvaluationRequest,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    # 校验 source 与参数
    if req.source == "online":
        if not req.kb_id:
            raise HTTPException(status_code=400, detail="线上采样评测必须指定 kb_id")
        kb = (
            await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == req.kb_id))
        ).scalar_one_or_none()
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")
        dataset_id = None
        sample_size = req.sample_size
    else:
        if not req.dataset_id:
            raise HTTPException(status_code=400, detail="测试集评测必须指定 dataset_id")
        ds = (
            await db.execute(select(EvaluationDataset).where(EvaluationDataset.id == req.dataset_id))
        ).scalar_one_or_none()
        if not ds:
            raise HTTPException(status_code=404, detail="测试集不存在")
        if (ds.case_count or 0) == 0:
            raise HTTPException(status_code=400, detail="测试集为空，请先添加用例")
        dataset_id = req.dataset_id
        kb_id = ds.kb_id
        if not kb_id:
            raise HTTPException(status_code=400, detail="测试集未关联知识库")
        kb = (
            await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
        ).scalar_one_or_none()
        if not kb:
            raise HTTPException(status_code=404, detail="关联知识库不存在")
        req.kb_id = kb_id
        sample_size = 0

    model = req.model or settings.DEFAULT_MODEL
    run = EvaluationRun(
        dataset_id=dataset_id,
        kb_id=req.kb_id,
        model=model,
        source=req.source,
        params={"temperature": req.temperature, "k": req.k},
        status=RunStatus.pending,
        sample_size=sample_size,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    # 异步执行
    run_evaluation.delay(run.id)

    return _run_to_resp(run)


@router.get("/runs", response_model=List[EvaluationRunResponse])
async def list_runs(
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    rows = (
        await db.execute(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(50))
    ).scalars().all()
    return [_run_to_resp(r) for r in rows]


@router.get("/runs/{run_id}", response_model=EvaluationRunResponse)
async def get_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    run = (
        await db.execute(select(EvaluationRun).where(EvaluationRun.id == run_id))
    ).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="评测运行不存在")
    results = (
        await db.execute(
            select(EvaluationResult)
            .where(EvaluationResult.run_id == run_id)
            .order_by(EvaluationResult.created_at.asc())
        )
    ).scalars().all()
    resp = _run_to_resp(run)
    data = resp.model_dump()
    data["results"] = [_result_to_resp(r) for r in results]
    return EvaluationRunResponse(**data)


@router.get("/runs/{run_id}/export")
async def export_run_csv(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    run = (
        await db.execute(select(EvaluationRun).where(EvaluationRun.id == run_id))
    ).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="评测运行不存在")
    results = (
        await db.execute(select(EvaluationResult).where(EvaluationResult.run_id == run_id))
    ).scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "question", "answer", "reference",
        "faithfulness", "answer_relevancy",
        "context_precision", "context_recall", "answer_correctness",
        "error",
    ])
    for r in results:
        writer.writerow([
            r.question, r.answer or "", r.reference or "",
            r.faithfulness if r.faithfulness is not None else "",
            r.answer_relevancy if r.answer_relevancy is not None else "",
            r.context_precision if r.context_precision is not None else "",
            r.context_recall if r.context_recall is not None else "",
            r.answer_correctness if r.answer_correctness is not None else "",
            r.error or "",
        ])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=evaluation_{run_id}.csv"},
    )


# ── 响应转换 ────────────────────────────────────────────────────
def _dataset_to_resp(ds: EvaluationDataset) -> EvaluationDatasetResponse:
    return EvaluationDatasetResponse(
        id=ds.id,
        name=ds.name,
        description=ds.description,
        kb_id=ds.kb_id,
        case_count=ds.case_count or 0,
        created_at=_iso(ds.created_at),
    )


def _case_to_resp(c: EvaluationCase) -> EvaluationCaseResponse:
    return EvaluationCaseResponse(
        id=c.id,
        dataset_id=c.dataset_id,
        question=c.question,
        reference=c.reference,
        source=c.source,
        created_at=_iso(c.created_at),
    )


def _run_to_resp(run: EvaluationRun) -> EvaluationRunResponse:
    return EvaluationRunResponse(
        id=run.id,
        dataset_id=run.dataset_id,
        kb_id=run.kb_id,
        model=run.model,
        source=run.source,
        status=run.status.value if isinstance(run.status, RunStatus) else run.status,
        error_message=run.error_message,
        metrics_summary=run.metrics_summary,
        sample_size=run.sample_size or 0,
        created_at=_iso(run.created_at),
        finished_at=_iso(run.finished_at),
    )


def _result_to_resp(r: EvaluationResult) -> EvaluationResultResponse:
    return EvaluationResultResponse(
        id=r.id,
        case_id=r.case_id,
        question=r.question,
        answer=r.answer,
        contexts=r.contexts,
        reference=r.reference,
        faithfulness=r.faithfulness,
        answer_relevancy=r.answer_relevancy,
        context_precision=r.context_precision,
        context_recall=r.context_recall,
        answer_correctness=r.answer_correctness,
        error=r.error,
    )
