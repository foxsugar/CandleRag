"""基于 ragas 的 RAG 评测核心（Phase 5）

支持两类指标：
- 无需标准答案：faithfulness（忠实度）、answer_relevancy（相关性）
- 需要标准答案：context_precision（上下文精度）、context_recall（上下文召回）、answer_correctness（回答正确性）
"""
import logging
from typing import List, Dict, Optional

from datasets import Dataset
from ragas import evaluate
from ragas.metrics import (
    faithfulness,
    answer_relevancy,
    context_precision,
    context_recall,
    answer_correctness,
)

from app.core.evaluation.llm_bridge import get_evaluation_llm, get_evaluation_embeddings

logger = logging.getLogger(__name__)

# 无需标准答案的指标
NO_REFERENCE_METRICS = [faithfulness, answer_relevancy]
# 需要标准答案的指标
REFERENCE_METRICS = [context_precision, context_recall, answer_correctness]

# 全部指标名（用于从 ragas 结果中提取）
METRIC_NAMES = [
    "faithfulness",
    "answer_relevancy",
    "context_precision",
    "context_recall",
    "answer_correctness",
]


def _to_jsonable(obj):
    """将 numpy / 其他非 JSON 原生类型转为可序列化对象"""
    if isinstance(obj, dict):
        return {k: _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(x) for x in obj]
    if isinstance(obj, (float, int)):
        return float(obj)
    return obj


def _is_nan(v) -> bool:
    try:
        fv = float(v)
        return fv != fv  # NaN
    except Exception:
        return False


def _build_dataset(rows: List[Dict]) -> Dataset:
    data = {
        "question": [r.get("question", "") for r in rows],
        "answer": [r.get("answer") or "" for r in rows],
        "contexts": [r.get("contexts") or [] for r in rows],
    }
    # 仅当存在任一标准答案时才加入 reference 列（ragas 据此启用相关指标）
    if any(r.get("reference") for r in rows):
        data["reference"] = [r.get("reference") or "" for r in rows]
    return Dataset.from_dict(data)


def evaluate_rows(rows: List[Dict], with_reference: bool = True) -> Dict:
    """对一组样本运行 ragas 评测。

    Args:
        rows: 每条样本 {"question", "answer", "contexts": [str], "reference"?: str}
        with_reference: 是否启用需要标准答案的指标

    Returns:
        {"mean_scores": {...}, "per_sample": [ {...}, ... ]}
    """
    if not rows:
        return {"mean_scores": {}, "per_sample": []}

    llm = get_evaluation_llm()
    embeddings = get_evaluation_embeddings()

    metrics = list(NO_REFERENCE_METRICS)
    if with_reference:
        metrics += REFERENCE_METRICS

    dataset = _build_dataset(rows)
    logger.info(f"Running ragas evaluation on {len(rows)} samples (with_reference={with_reference})")

    result = evaluate(
        dataset,
        metrics=metrics,
        llm=llm,
        embeddings=embeddings,
        raise_exceptions=False,
    )

    # ragas 0.2.x 返回 Result 对象：result.scores 为逐条评分列表（dict）
    per_sample = _to_jsonable(result.scores)

    # 自行计算各指标均值（跳过 None / NaN）
    mean_scores: Dict[str, float] = {}
    if per_sample:
        for key in per_sample[0].keys():
            vals = [s.get(key) for s in per_sample if s.get(key) is not None and not _is_nan(s.get(key))]
            if vals:
                mean_scores[key] = round(sum(float(v) for v in vals) / len(vals), 4)

    logger.info(f"Ragas mean scores: {mean_scores}")
    return {"mean_scores": mean_scores, "per_sample": per_sample}
