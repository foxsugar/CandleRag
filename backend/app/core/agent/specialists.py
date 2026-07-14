"""Multi-Agent 专家节点实现（Phase 5: 高级演进）

定义可被 Supervisor 调度的多个 Specialist：
- retrieval_specialist : 知识库检索 + 生成（RAG）
- web_specialist       : 外部知识（无可用搜索 API 时退化为通用知识回答）
- analysis_specialist  : 对已有材料做深度分析 / 对比 / 总结

每个 specialist 是纯异步函数，接收问题 + 上下文，返回文本结果。
"""
import logging
from typing import Optional

from app.config.settings import settings
from app.core.rag.context_builder import build_context
from app.core.rag.langfuse_tracing import get_litellm_callbacks
from app.core.graphrag.retriever import graph_augmented_search

logger = logging.getLogger(__name__)


async def _call_llm(messages: list[dict], model: Optional[str] = None, temperature: float = 0.7) -> str:
    from litellm import acompletion
    kwargs = {
        "model": model or settings.DEFAULT_MODEL,
        "messages": messages,
        "temperature": temperature,
        "api_key": settings.LITELLM_API_KEY,
        "api_base": settings.LITELLM_API_BASE,
    }
    cb = get_litellm_callbacks()
    if cb:
        kwargs["callbacks"] = cb
    resp = await acompletion(**kwargs)
    return resp.choices[0].message.content or ""


async def _retrieve_docs(question: str, collection_name: str, k: int = 8) -> list[dict]:
    """检索分片（优先 GraphRAG 增强，失败回退纯向量）"""
    from langchain_ollama import OllamaEmbeddings
    from app.db.vector_store import get_vector_store

    try:
        embedding_fn = OllamaEmbeddings(model=settings.EMBEDDING_MODEL, base_url=settings.OLLAMA_BASE_URL)
        import asyncio
        emb = await asyncio.to_thread(embedding_fn.embed_query, question)
        vs = get_vector_store()

        async def _vs(q, n):
            return await asyncio.to_thread(vs.similarity_search, collection_name, emb, k=n)

        try:
            return await graph_augmented_search(
                collection_name, question, _vs, k=k, model=settings.DEFAULT_MODEL
            )
        except Exception as e:
            logger.warning(f"图增强检索失败，回退向量检索: {e}")
            return await _vs(question, k)
    except Exception as e:
        logger.error(f"retrieval_specialist 检索失败: {e}")
        return []


async def retrieval_specialist(question: str, collection_name: Optional[str], model: Optional[str] = None) -> str:
    if not collection_name:
        return "（未指定知识库，无法检索）"
    docs = await _retrieve_docs(question, collection_name)
    if not docs:
        return "（知识库中未检索到相关文档）"
    context = build_context(docs, max_tokens=3000)
    answer = await _call_llm([
        {"role": "system", "content": "你是检索专家，请基于知识库上下文提取与问题直接相关的关键事实，简明扼要，保留引用来源。"},
        {"role": "user", "content": f"问题：{question}\n\n知识库上下文：\n{context}"},
    ], model, temperature=0.3)
    return answer


async def web_specialist(question: str, model: Optional[str] = None) -> str:
    """外部知识专家（无搜索 API 时，由 LLM 基于通用知识回答并明确标注）"""
    answer = await _call_llm([
        {"role": "system", "content": "你是外部知识专家。在无法实时联网时，请基于你掌握的通用知识回答，并明确说明信息可能非最新。"},
        {"role": "user", "content": f"问题：{question}"},
    ], model, temperature=0.5)
    return f"[外部知识]{answer}"


async def analysis_specialist(question: str, materials: list[str], model: Optional[str] = None) -> str:
    """分析专家：对其他 specialist 的材料做深度分析 / 对比 / 总结"""
    joined = "\n\n".join(f"【材料{idx+1}】\n{m}" for idx, m in enumerate(materials))
    answer = await _call_llm([
        {"role": "system", "content": "你是分析专家。请综合下列材料，对问题做深入对比、归因或总结，给出结构化、有洞见的结论。"},
        {"role": "user", "content": f"问题：{question}\n\n已有材料：\n{joined}"},
    ], model, temperature=0.4)
    return answer
