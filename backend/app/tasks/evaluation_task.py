"""RAG 评测 Celery 任务（Phase 5）

评测会多次调用 LLM（ragas 指标），耗时较长，故放入 Celery 后台执行。
API 创建 EvaluationRun 记录后，将 run_id 交给本任务异步执行。
"""
import asyncio
import logging
from datetime import datetime

from app.tasks.celery_app import celery_app
from sqlalchemy import select

from app.db.session import async_session
from app.db.models.evaluation import (
    EvaluationRun,
    EvaluationResult,
    EvaluationDataset,
    EvaluationCase,
    RunStatus,
)
from app.db.models.knowledge import KnowledgeBase
from app.core.evaluation.runner import (
    build_eval_pipeline,
    run_single_query,
    sample_online_queries,
)
from app.core.evaluation.ragas_evaluator import evaluate_rows, METRIC_NAMES

logger = logging.getLogger(__name__)


def _f(v):
    if v is None:
        return None
    try:
        fv = float(v)
    except Exception:
        return None
    if fv != fv:  # NaN
        return None
    return fv


@celery_app.task(bind=True, name="run_evaluation", max_retries=1)
def run_evaluation(self, run_id: str):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_run(run_id))
    finally:
        loop.close()


async def _run(run_id: str):
    async with async_session() as db:
        run = (
            await db.execute(select(EvaluationRun).where(EvaluationRun.id == run_id))
        ).scalar_one_or_none()
        if not run:
            logger.error(f"Evaluation run {run_id} not found")
            return

        run.status = RunStatus.running
        await db.commit()

        try:
            pipeline = build_eval_pipeline()

            collection_name = None
            if run.kb_id:
                kb = (
                    await db.execute(
                        select(KnowledgeBase).where(KnowledgeBase.id == run.kb_id)
                    )
                ).scalar_one_or_none()
                if kb:
                    collection_name = kb.chroma_collection

            params = run.params or {}
            model = run.model
            temperature = float(params.get("temperature", 0.0))
            k = int(params.get("k", 10))

            rows: List[dict] = []
            meta: List[Tuple] = []  # (case_id, question, answer, contexts, reference)

            if run.source == "online":
                questions = await sample_online_queries(db, run.kb_id, run.sample_size or 20)
                for q in questions:
                    try:
                        answer, contexts, _ = await run_single_query(
                            pipeline, q, collection_name, model, temperature, k
                        )
                    except Exception as e:
                        logger.warning(f"Online query failed: {q[:30]}... {e}")
                        answer, contexts = "", []
                    rows.append({"question": q, "answer": answer, "contexts": contexts})
                    meta.append((None, q, answer, contexts, None))
            else:
                cases = (
                    await db.execute(
                        select(EvaluationCase).where(EvaluationCase.dataset_id == run.dataset_id)
                    )
                ).scalars().all()
                for case in cases:
                    try:
                        answer, contexts, _ = await run_single_query(
                            pipeline, case.question, collection_name, model, temperature, k
                        )
                    except Exception as e:
                        logger.warning(f"Case query failed: {case.question[:30]}... {e}")
                        answer, contexts = "", []
                    rows.append({
                        "question": case.question,
                        "answer": answer,
                        "contexts": contexts,
                        "reference": case.reference,
                    })
                    meta.append((case.id, case.question, answer, contexts, case.reference))

            with_reference = any(r.get("reference") for r in rows)
            eval_out = evaluate_rows(rows, with_reference=with_reference)
            mean_scores = eval_out["mean_scores"]
            per_sample = eval_out["per_sample"]

            # 逐条写入结果
            for m, score in zip(meta, per_sample):
                case_id, question, answer, contexts, reference = m
                db.add(EvaluationResult(
                    run_id=run.id,
                    case_id=case_id,
                    question=question,
                    answer=answer,
                    contexts=contexts,
                    reference=reference,
                    faithfulness=_f(score.get("faithfulness")),
                    answer_relevancy=_f(score.get("answer_relevancy")),
                    context_precision=_f(score.get("context_precision")),
                    context_recall=_f(score.get("context_recall")),
                    answer_correctness=_f(score.get("answer_correctness")),
                ))

            run.metrics_summary = mean_scores
            run.status = RunStatus.done
            run.sample_size = len(rows)
            run.finished_at = datetime.now()
            await db.commit()
            logger.info(f"Evaluation run {run_id} done: {mean_scores}")

        except Exception as e:
            logger.exception(f"Evaluation run {run_id} failed")
            run.status = RunStatus.failed
            run.error_message = str(e)[:2000]
            run.finished_at = datetime.now()
            await db.commit()
