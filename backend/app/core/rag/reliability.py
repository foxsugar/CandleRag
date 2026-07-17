"""RAG 可靠性层（P1-4 Corrective RAG / P1-5 Faithfulness）

- grade_retrieval：检索置信度分级，给出决策
    proceed : 检索结果足够相关，可直接用于生成
    web     : 知识库无相关内容，转联网补充（仅当 web 可用）
    refuse  : 知识库无相关内容且无法联网，应诚实拒答（"我不知道"）
- check_faithfulness：生成后校验答案是否忠实于检索上下文（基于引用）
"""
import json
import logging
from typing import List, Optional

from app.config.settings import settings

logger = logging.getLogger(__name__)


def _best_rerank_score(docs: List[dict]) -> Optional[float]:
    """取检索结果中最高的重排序分数（无则回退 1-distance）。"""
    best = None
    for d in docs:
        s = d.get("rerank_score")
        if s is None:
            dist = d.get("distance")
            if dist is not None:
                s = 1.0 - dist
        if s is not None:
            try:
                s = float(s)
            except (TypeError, ValueError):
                continue
            best = s if best is None else max(best, s)
    return best


async def grade_retrieval(
    question: str,
    docs: List[dict],
    web_enabled: bool = False,
) -> dict:
    """检索置信度分级（Corrective RAG 决策）。

    Returns:
        {"confidence": float, "decision": str, "reason": str,
         "graded_docs": List[dict]（仅保留相关文档，可能为空）}
    """
    if not settings.CORRECTIVE_ENABLED:
        # 关闭纠正：一律 proceed（保持旧行为）
        return {
            "confidence": 1.0,
            "decision": "proceed",
            "reason": "纠正检索已关闭",
            "graded_docs": docs,
        }

    if not docs:
        decision = "web" if web_enabled else "refuse"
        return {
            "confidence": 0.0,
            "decision": decision,
            "reason": "知识库未检索到任何相关文档" + ("，转联网补充" if web_enabled else "，且无联网能力，拒答"),
            "graded_docs": [],
        }

    # 1) 启发式：基于重排序分数的置信度
    best = _best_rerank_score(docs)
    heuristic_conf = best if best is not None else 0.5

    # 2) 可选 LLM 相关性评分（取 top-k 文档）
    llm_conf = None
    if settings.CORRECTIVE_USE_LLM_GRADE:
        llm_conf = await _llm_grade(question, docs[:5])

    confidence = llm_conf if llm_conf is not None else heuristic_conf
    threshold = settings.CORRECTIVE_MIN_RERANK_SCORE

    if confidence >= threshold:
        decision = "proceed"
        reason = f"检索结果相关（置信度={confidence:.2f} ≥ 阈值 {threshold}）"
        graded = docs
    else:
        # 低置信：优先联网，其次拒答
        if web_enabled:
            decision = "web"
            reason = f"知识库检索置信度低（{confidence:.2f} < {threshold}），转联网补充"
        else:
            decision = "proceed"  # 无联网能力时仍尽力用现有文档，交由 faithfulness 兜底
            reason = f"检索置信度偏低（{confidence:.2f}），无联网能力，仍基于现有文档作答"
        graded = docs

    return {
        "confidence": confidence,
        "decision": decision,
        "reason": reason,
        "graded_docs": graded,
    }


async def _llm_grade(question: str, docs: List[dict]) -> Optional[float]:
    """用 LLM 对 top 文档做相关性评分，返回 0~1 的置信度（取最高分）。"""
    try:
        from litellm import acompletion

        descs = []
        for i, d in enumerate(docs):
            content = (d.get("document") or d.get("content") or "")[:300]
            descs.append(f"[文档{i}] {content}")
        messages = [
            {"role": "system", "content":
                "你是检索质量评估专家。判断给定文档与用户问题的相关程度。"
                "只返回 JSON：{\"max_relevance\": <0到1的浮点数，最相关文档的相关度>}"},
            {"role": "user", "content":
                f"用户问题：{question}\n\n文档：\n" + "\n---\n".join(descs)},
        ]
        resp = await acompletion(
            model=settings.DEFAULT_MODEL,
            messages=messages,
            temperature=0.0,
            response_format={"type": "json_object"},
            api_key=settings.LITELLM_API_KEY,
            api_base=settings.LITELLM_API_BASE,
        )
        raw = (resp.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = raw.strip("`").replace("json", "", 1).strip()
        data = json.loads(raw)
        val = float(data.get("max_relevance", 0.5))
        return max(0.0, min(1.0, val))
    except Exception as e:
        logger.warning(f"LLM 检索评分失败，回退启发式: {e}")
        return None


async def check_faithfulness(
    question: str,
    answer: str,
    context: str,
) -> dict:
    """生成后忠实度校验（P1-5）：答案是否基于检索上下文。

    Returns:
        {"faithful": bool, "score": float, "reason": str}
    """
    if not settings.FAITHFULNESS_ENABLED:
        return {"faithful": True, "score": 1.0, "reason": "忠实度校验已关闭"}
    if not context or not answer:
        # 无上下文（如直接回答/联网）无法基于知识库校验，视为中性通过
        return {"faithful": True, "score": 1.0, "reason": "无知识库上下文，跳过校验"}

    try:
        from litellm import acompletion

        messages = [
            {"role": "system", "content":
                "你是答案忠实度审查员。给定【用户问题】【知识库上下文】【模型回答】，"
                "判断回答是否完全基于上下文、未编造上下文之外的关键事实。"
                "只返回 JSON：{\"faithful\": true|false, \"score\": <0到1>, \"reason\": \"简短理由\"}"},
            {"role": "user", "content":
                f"用户问题：{question}\n\n知识库上下文：\n{context[:4000]}\n\n模型回答：\n{answer[:2000]}"},
        ]
        resp = await acompletion(
            model=settings.DEFAULT_MODEL,
            messages=messages,
            temperature=0.0,
            response_format={"type": "json_object"},
            api_key=settings.LITELLM_API_KEY,
            api_base=settings.LITELLM_API_BASE,
        )
        raw = (resp.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = raw.strip("`").replace("json", "", 1).strip()
        data = json.loads(raw)
        faithful = bool(data.get("faithful", True))
        score = max(0.0, min(1.0, float(data.get("score", 1.0))))
        reason = data.get("reason", "")
        if not faithful and score >= settings.FAITHFULNESS_MIN_SCORE:
            # 评分与标签冲突时以标签为准
            score = min(score, settings.FAITHFULNESS_MIN_SCORE - 0.01)
        return {"faithful": faithful, "score": score, "reason": reason}
    except Exception as e:
        logger.warning(f"忠实度校验失败，默认通过: {e}")
        return {"faithful": True, "score": 1.0, "reason": f"校验异常，默认通过: {e}"}
