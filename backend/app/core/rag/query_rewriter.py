"""查询改写模块：结合对话历史改写用户查询"""
import logging
from typing import List, Optional

logger = logging.getLogger(__name__)


def rewrite_query(
    original_query: str,
    history: Optional[List[dict]] = None,
    llm_client=None,
    model: str = "gpt-4o-mini",
) -> str:
    """结合对话历史改写用户查询，消除指代歧义

    若没有对话历史或 llm_client 不可用，直接返回原查询。
    Phase 1 暂不接入 LLM 改写，直接返回原查询。
    """
    if not history or not llm_client:
        return original_query

    # Phase 1: 简单拼接，后续可升级为 LLM 改写
    context = "\n".join(
        [f"{'用户' if m['role'] == 'user' else '助手'}: {m['content'][-200:]}"
         for m in history[-4:]]
    )

    prompt = (
        "基于以下对话历史，将用户的最新问题改写为一个独立的、包含完整上下文的问题。\n"
        "只返回改写后的问题，不要任何解释。\n\n"
        f"对话历史：\n{context}\n\n"
        f"用户最新问题：{original_query}\n\n"
        "改写后的问题："
    )

    try:
        response = llm_client.complete(prompt, model=model, temperature=0)
        rewritten = response.strip().strip('"').strip("'")
        logger.info(f"Query rewritten: '{original_query}' -> '{rewritten}'")
        return rewritten
    except Exception as e:
        logger.warning(f"Query rewrite failed, using original: {e}")
        return original_query
