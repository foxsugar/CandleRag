"""Adaptive RAG 动态策略选择（Phase 5: 高级演进）

根据查询复杂度、知识库可用性、文档规模等动态选择最优回答策略：
- direct     : 无需检索，直接回答（闲聊/常识）
- naive      : 朴素向量 RAG（单轮检索 + 生成）
- agent      : 完整 Agent 工作流（路由/改写/评分/反思）
- graph      : GraphRAG 图增强检索
- multi_agent: 多 Agent 协作（Supervisor + Specialist）
- web        : 需要外部网络信息

选择逻辑：先由 LLM 判断复杂度与需求，再用启发式规则映射为具体策略；
若请求显式指定策略则优先采纳（仅覆盖默认）。
"""
import json
import logging
import re
from typing import Optional

from app.config.settings import settings

logger = logging.getLogger(__name__)


ADAPTIVE_PROMPT = """你是一个检索策略规划专家。分析用户问题，判断其复杂度与所需能力。

请评估：
1. complexity: 问题复杂度
   - simple  : 单事实、闲聊、常识、简单计算
   - medium  : 需要结合一篇/少量文档的明确信息
   - complex : 需要跨文档推理、对比、多步分析、汇总
2. needs_retrieval: 是否必须从知识库检索（false 表示可直接回答或需联网）
3. needs_web: 是否需要最新外部网络信息
4. needs_multi_step: 是否需要多步推理/多工具协作
5. reason: 简短理由

只返回 JSON：
{"complexity": "simple|medium|complex", "needs_retrieval": true|false, "needs_web": true|false, "needs_multi_step": true|false, "reason": "..."}"""


async def classify_query(
    question: str,
    model: Optional[str] = None,
) -> dict:
    """调用 LLM 对查询做复杂度/需求分类（带启发式兜底）"""
    messages = [
        {"role": "system", "content": ADAPTIVE_PROMPT},
        {"role": "user", "content": f"问题：{question}"},
    ]
    try:
        from litellm import acompletion
        resp = await acompletion(
            model=model or settings.DEFAULT_MODEL,
            messages=messages,
            temperature=0.0,
            response_format={"type": "json_object"},
            api_key=settings.LITELLM_API_KEY,
            api_base=settings.LITELLM_API_BASE,
        )
        raw = (resp.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1] if len(lines) > 2 else lines)
        result = json.loads(raw)
        result.setdefault("complexity", "medium")
        result.setdefault("needs_retrieval", True)
        result.setdefault("needs_web", False)
        result.setdefault("needs_multi_step", False)
        return result
    except Exception as e:
        logger.warning(f"Adaptive 分类失败，使用启发式兜底: {e}")
        return _heuristic_classify(question)


def _heuristic_classify(question: str) -> dict:
    """无 LLM 时的简单启发式分类"""
    q = question.strip()
    needs_web = any(k in q for k in ("最新", "今天", "新闻", "2025", "2026", "实时"))
    # 长问题 / 含对比词 → 复杂
    complex_hint = any(k in q for k in ("对比", "区别", "比较", "分析", "总结", "为什么", "如何", "步骤", "方案"))
    if len(q) > 60 or complex_hint:
        complexity = "complex"
    elif len(q) > 20:
        complexity = "medium"
    else:
        complexity = "simple"
    return {
        "complexity": complexity,
        "needs_retrieval": True,
        "needs_web": needs_web,
        "needs_multi_step": complexity == "complex",
        "reason": "启发式兜底",
    }


def select_strategy(
    classification: dict,
    has_kb: bool,
    doc_count: int = 0,
    requested: Optional[str] = None,
    graph_available: bool = False,
) -> str:
    """将分类结果映射为具体执行策略

    Args:
        classification: classify_query 的返回
        has_kb: 是否指定了知识库
        doc_count: 知识库文档数量（0 表示未知）
        requested: 用户/前端显式指定的策略（优先级最高，仅当合理）
        graph_available: 该知识库是否已构建图谱
    """
    # 显式策略优先（但 direct/web 不受 kb 限制）
    if requested in ("direct", "naive", "agent", "graph", "multi_agent", "web"):
        if requested in ("graph", "naive", "agent", "multi_agent") and not has_kb:
            logger.info(f"请求策略 {requested} 但无知识库，回退 agent/direct")
            return "direct" if not has_kb else "agent"
        if requested == "graph" and not graph_available:
            logger.info("请求 graph 但图谱未构建，回退 agent")
            return "agent" if has_kb else "direct"
        return requested

    complexity = classification.get("complexity", "medium")
    needs_retrieval = classification.get("needs_retrieval", True)
    needs_web = classification.get("needs_web", False)
    needs_multi_step = classification.get("needs_multi_step", False)

    if needs_web and not has_kb:
        return "web"
    if not needs_retrieval and not has_kb:
        return "direct"

    if not has_kb:
        return "direct"

    # 有知识库
    if needs_multi_step and complexity == "complex":
        return "multi_agent"
    if graph_available and complexity in ("complex", "medium"):
        return "graph"
    if complexity == "complex":
        return "agent"
    if complexity == "simple":
        return "naive"
    return "agent"
