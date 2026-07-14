"""评测运行辅助：构建 RAG 流水线、单条问答、自动出题、线上采样（Phase 5）"""
import asyncio
import json
import logging
import re
from typing import List, Dict, Optional, Tuple

from sqlalchemy import select, func

from app.config.settings import settings
from app.db.models.document_chunk import DocumentChunk
from app.db.models.message import Message, MessageRole
from app.db.models.conversation import Conversation

logger = logging.getLogger(__name__)


# ── RAG 流水线构建 ──────────────────────────────────────────────
def build_eval_pipeline():
    """构建用于评测的 RAG 流水线（复用项目现有检索/生成逻辑）"""
    from langchain_ollama import OllamaEmbeddings
    from litellm import completion as litellm_completion
    from app.core.rag.retriever import ChromaRetriever
    from app.core.rag.pipeline import RAGPipeline
    from app.db.vector_store import get_vector_store

    embedding_fn = OllamaEmbeddings(
        model=settings.EMBEDDING_MODEL,
        base_url=settings.OLLAMA_BASE_URL,
    )
    retriever = ChromaRetriever(embedding_function=embedding_fn)
    pipeline = RAGPipeline(
        retriever=retriever,
        vector_store=get_vector_store(),
        llm_client=litellm_completion,
    )
    return pipeline


async def run_single_query(
    pipeline,
    question: str,
    collection_name: str,
    model: str,
    temperature: float,
    k: int,
) -> Tuple[str, List[str], list]:
    """对单个问题跑完整 RAG，返回 (answer, contexts, docs)"""
    docs = await pipeline.retrieve(question, collection_name, k)

    if pipeline.use_context_compression:
        from app.core.rag.context_builder import compress_context_sliding_window
        context = compress_context_sliding_window(docs, question)
    else:
        from app.core.rag.context_builder import build_context
        context = build_context(docs)

    answer, _, _ = await pipeline.generate(question, context, model, temperature)
    contexts = [d.get("document", d.get("content", "")) for d in docs]
    return answer, contexts, docs


# ── 从知识库文档自动出题 ────────────────────────────────────────
async def generate_test_cases(
    db, kb, num_cases: int, sample: int
) -> List[Dict]:
    """从知识库随机抽取 chunk，调用 LLM 生成 (问题, 标准答案) 测试用例"""
    total = await db.execute(
        select(func.count(DocumentChunk.id)).where(DocumentChunk.kb_id == kb.id)
    )
    count = total.scalar() or 0
    if count == 0:
        return []

    rows = await db.execute(
        select(DocumentChunk)
        .where(DocumentChunk.kb_id == kb.id)
        .order_by(func.random())
        .limit(min(sample, count))
    )
    chunks = list(rows.scalars().all())

    cases: List[Dict] = []
    for ch in chunks:
        if len(cases) >= num_cases:
            break
        qa = await asyncio.to_thread(_ask_llm_for_qa, ch.content)
        if qa:
            cases.append({
                "question": qa["question"],
                "reference": qa["answer"],
                "source": "generated",
            })
    logger.info(f"Generated {len(cases)} test cases from KB {kb.id}")
    return cases


def _ask_llm_for_qa(chunk_text: str) -> Optional[Dict]:
    """调用 LLM 基于文档片段生成一道问答对（同步，在线程中执行）"""
    from litellm import completion

    prompt = (
        "你是一个评测测试集生成助手。请基于下面的文档片段，生成一道用于检验检索与回答质量的问题，"
        "并给出该问题的标准答案。要求：\n"
        "1. 问题应能通过该片段内容回答；\n"
        "2. 标准答案必须严格基于片段内容，不要编造片段中没有的信息；\n"
        "3. 答案简洁准确。\n\n"
        f"文档片段：\n{chunk_text[:2000]}\n\n"
        '请严格以 JSON 格式返回，例如：{"question": "问题文本", "answer": "标准答案文本"}'
    )
    try:
        resp = completion(
            model=settings.EVAL_LLM_MODEL or settings.DEFAULT_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            api_key=settings.LITELLM_API_KEY,
            api_base=settings.LITELLM_API_BASE,
        )
        content = resp.choices[0].message.content or ""
    except Exception as e:
        logger.warning(f"LLM QA generation failed: {e}")
        return None

    return _extract_json_qa(content)


def _extract_json_qa(content: str) -> Optional[Dict]:
    """从 LLM 输出中稳健地解析出 JSON 对象"""
    content = content.strip()
    # 去掉可能的代码围栏
    if content.startswith("```"):
        content = re.sub(r"^```[a-zA-Z]*\n?", "", content)
        content = re.sub(r"\n?```$", "", content)
    try:
        data = json.loads(content)
    except Exception:
        # 退而求其次：截取第一个 {...} 块
        m = re.search(r"\{.*\}", content, re.DOTALL)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
        except Exception:
            return None
    q = (data.get("question") or "").strip()
    a = (data.get("answer") or "").strip()
    if q and a:
        return {"question": q, "answer": a}
    return None


# ── 线上采样：抽取真实用户提问 ──────────────────────────────────
async def sample_online_queries(db, kb_id: str, sample_size: int) -> List[str]:
    """抽取指定知识库下最近的若干真实用户提问，用于线上采样评测"""
    rows = await db.execute(
        select(Message.content)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Conversation.kb_id == kb_id)
        .where(Message.role == MessageRole.user)
        .order_by(Message.created_at.desc())
        .limit(sample_size)
    )
    return [r[0] for r in rows.all() if r[0]]
