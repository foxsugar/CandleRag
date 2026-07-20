"""聊天 API（SSE 流式输出）— Phase 2/5：支持 Agent / GraphRAG / Multi-Agent / Adaptive / A/B

策略分发：
- agent       : 完整 Agent 工作流（路由/改写/评分/反思）
- rag/naive   : 朴素向量 RAG（单轮检索 + 生成）
- graph       : GraphRAG 图增强检索 + 生成
- multi_agent : 多 Agent 协作（Supervisor + Specialist）
- direct/web  : 无检索直接回答
未显式指定时，Adaptive RAG 根据查询复杂度与知识库可用性动态选择策略。
A/B 测试激活时，变体配置覆盖 model/temperature/strategy。
"""
import asyncio
import json
import logging
import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_db, get_vector_store, require_user
from app.core.rag.pipeline import RAGPipeline
from app.core.rag.context_builder import build_context, build_rag_prompt, compress_history
from app.core.rag.retriever import ChromaRetriever
from app.core.rag.adaptive import classify_query, select_strategy
from app.core.rag.highlight import compute_highlights, compute_semantic_highlights_batch
from app.core.rag.web_search import (
    web_search as run_web_search,
    format_web_context,
    web_results_to_citations,
)
from app.core.rag import reliability
from app.core.rag.semantic_cache import get_semantic_cache
from app.core.rag.embeddings import embed_query
from app.core.memory.conversation_summary import (
    get_conversation_summary,
    maybe_update_summary,
)
from app.core.graphrag.retriever import graph_augmented_search
from app.core.graphrag.store import get_graph_store
from app.db.vector_store import VectorStoreManager
from app.db.models.knowledge import KnowledgeBase
from app.db.models.message import MessageRole
from app.db.models.user import User
from app.schemas.chat import ChatRequest, AgentConfigSchema
from app.services.conversation_service import ConversationService
from app.config.settings import settings
from app.core.security.injection_scan import scan_text, scan_web_results, detect_prompt_leak
from sqlalchemy import select

logger = logging.getLogger(__name__)

router = APIRouter()


def _build_citation(d: dict, query: str) -> dict:
    """构造单条引用来源，并基于用户问题计算高亮偏移（相对截断后的 content）。"""
    raw = d.get("document") or d.get("content", "")
    content = raw[:300]
    dist = d.get("distance")
    return {
        "chunk_id": d.get("id", ""),
        "content": content,
        "highlights": compute_highlights(content, query),
        "document": d.get("metadata", {}).get("filename", "未知"),
        "document_id": d.get("metadata", {}).get("document_id", ""),
        "page": d.get("metadata", {}).get("page_index"),
        "file_type": d.get("metadata", {}).get("file_type"),
        "source_level": d.get("metadata", {}).get("source_level", "unknown"),
        "score": round(1 - dist, 4) if dist is not None else None,
    }


async def _fetch_cached_sentences(db, chroma_ids: list) -> dict:
    """批量取 chunk 预存句向量，返回 {chroma_id: [[start, end, vec], ...]}。

    用于语义高亮：命中 chunk 若已索引预存句向量，则查询时零句子 Ollama 调用。
    """
    if not chroma_ids:
        return {}
    try:
        from sqlalchemy import select
        from app.db.models.document_chunk import DocumentChunk

        result = await db.execute(
            select(DocumentChunk.chroma_id, DocumentChunk.sentence_embeddings).where(
                DocumentChunk.chroma_id.in_(chroma_ids)
            )
        )
        out = {}
        for cid, sents in result.all():
            if sents:
                out[cid] = sents
        return out
    except Exception as e:
        logger.warning(f"Fetch cached sentences failed: {e}")
        return {}


def _get_llm_client():
    """获取 LiteLLM 客户端（懒加载）"""
    try:
        from litellm import completion
        return completion
    except ImportError:
        logger.warning("LiteLLM not available")
        return None


def _create_pipeline(db: AsyncSession, vector_store: VectorStoreManager) -> RAGPipeline:
    """创建 RAG Pipeline 实例"""
    from app.core.rag.embeddings import get_embedding_fn

    embedding_fn = get_embedding_fn()
    if embedding_fn is None:
        logger.warning("Embedding client unavailable; retrieval will be disabled")

    retriever = ChromaRetriever(embedding_function=embedding_fn) if embedding_fn else None
    pipeline = RAGPipeline(
        retriever=retriever,
        vector_store=vector_store,
        llm_client=_get_llm_client(),
        db=db,
    )
    return pipeline


@router.post("/completions")
async def chat_completions(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    current_user: User = Depends(require_user),
):
    """SSE 流式聊天接口（支持多种策略 + Adaptive + A/B 测试）"""
    conv_service = ConversationService(db)

    # L2: 用户输入注入扫描
    if settings.INJECTION_SCAN_ENABLED:
        _scan = scan_text(request.message)
        if _scan["hit"]:
            if settings.INJECTION_SCAN_ACTION == "block":
                raise HTTPException(
                    status_code=400,
                    detail="输入包含疑似提示词注入内容，已拒绝处理。",
                )
            logger.warning(
                f"[注入扫描] 用户输入疑似注入 matched={_scan['matched']} query={request.message[:80]}"
            )

    # 0. 用户记忆注入（个性化）：检索该用户历史记忆，注入后续 prompt
    memory_block = ""
    if settings.MEMORY_ENABLED and current_user.memory_enabled:
        try:
            from app.core.memory.extractor import build_memory_block
            memory_block = await build_memory_block(db, current_user.id)
        except Exception as e:
            logger.warning(f"记忆检索失败，跳过注入: {e}")

    # 1. 获取或创建对话
    conversation_id = request.conversation_id
    if conversation_id:
        conv = await conv_service.get_by_id(conversation_id, user_id=current_user.id)
        if not conv:
            raise HTTPException(status_code=404, detail="对话不存在")
    else:
        agent_config_dict = request.agent_config.model_dump() if request.agent_config else None
        conv = await conv_service.create(
            title=request.message[:50] + ("..." if len(request.message) > 50 else ""),
            kb_id=request.kb_id,
            agent_config=agent_config_dict,
            user_id=current_user.id,
        )
        conversation_id = conv.id

    # 2. 保存用户消息
    await conv_service.add_message(
        conversation_id=conversation_id,
        role=MessageRole.user,
        content=request.message,
        user_id=current_user.id,
    )

    # 3. 获取历史消息
    history = await conv_service.get_history_messages(conversation_id, limit=10)

    # 4. 如果指定了知识库，获取 Chroma 集合名
    collection_name = None
    target_kb_ids: list = []
    if request.kb_id:
        result = await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == request.kb_id)
        )
        kb = result.scalar_one_or_none()
        if kb:
            collection_name = kb.chroma_collection
            target_kb_ids.append(kb.id)

    # 4b. 解析跨知识库检索集合列表（P2-7）
    # 优先级：kb_ids（显式多库） > search_all（全部库） > 单库 kb_id
    collection_names: list = []
    search_all_mode = False
    if settings.CROSS_KB_ENABLED and request.kb_ids:
        kb_rows = await db.execute(
            select(KnowledgeBase.id, KnowledgeBase.chroma_collection).where(
                KnowledgeBase.id.in_(request.kb_ids)
            )
        )
        for kid, cn in kb_rows.all():
            if cn:
                collection_names.append(cn)
                target_kb_ids.append(kid)
    if settings.CROSS_KB_ENABLED and request.search_all and not collection_names:
        search_all_mode = True
        kb_rows = await db.execute(
            select(KnowledgeBase.id, KnowledgeBase.chroma_collection)
        )
        for kid, cn in kb_rows.all():
            if cn:
                collection_names.append(cn)
                target_kb_ids.append(kid)
    if not collection_names and collection_name:
        collection_names = [collection_name]

    # 4c. P2-9 知识库访问权限校验（legacy 无成员记录的库仍视为公开）
    if target_kb_ids:
        from app.services.kb_collaboration_service import KBCollaborationService

        collab = KBCollaborationService(db)
        share_token = getattr(request, "kb_share_token", None)
        accessible: list = []
        denied_explicit = False
        for kid, cn in zip(target_kb_ids, collection_names):
            ok = await collab.has_access(
                kid, current_user.id, "viewer",
                share_token=share_token, superuser=current_user.is_superuser,
            )
            if ok:
                accessible.append(cn)
            elif not search_all_mode:
                denied_explicit = True
        if denied_explicit:
            raise HTTPException(status_code=403, detail="无权访问指定的知识库")
        collection_names = accessible
    if not collection_names and collection_name:
        collection_names = [collection_name]

    # 4c. 读取对话长期摘要（P2-8），注入后续 prompt 作为长期上下文
    summary = ""
    if settings.CONV_SUMMARY_ENABLED and conversation_id:
        try:
            summary = await get_conversation_summary(db, conversation_id)
        except Exception as e:
            logger.warning(f"读取对话摘要失败，跳过注入: {e}")

    agent_config = request.agent_config

    # 5. A/B 测试：解析变体（覆盖 model/temperature/strategy）
    ab_ctx: Optional[dict] = None
    if settings.AB_TEST_ENABLED:
        from app.api.routes.ab_test import resolve_variant
        bucket = request.ab_bucket_key or conversation_id or str(uuid.uuid4())
        resolved = await resolve_variant(db, request.kb_id, bucket)
        if resolved:
            exp, variant = resolved
            ab_ctx = {"experiment_id": exp.id, "variant_id": variant.id}
            vcfg = variant.config
            request.model = vcfg.get("model", request.model)
            request.temperature = vcfg.get("temperature", request.temperature)
            if vcfg.get("strategy"):
                request.strategy = vcfg["strategy"]
            logger.info(f"A/B 命中实验 {exp.id} 变体 {variant.name}")

    # 6. 确定策略
    strategy = request.strategy
    if agent_config is not None and agent_config.enabled:
        strategy = strategy or "agent"
    elif not strategy and settings.ADAPTIVE_ENABLED:
        try:
            classification = await classify_query(request.message, request.model)
        except Exception as e:
            logger.warning(f"Adaptive 分类异常，回退: {e}")
            classification = {"complexity": "medium", "needs_retrieval": True,
                              "needs_web": False, "needs_multi_step": False}
        graph_available = bool(
            collection_name and settings.GRAPHRAG_ENABLED
            and get_graph_store().exists(collection_name)
        )
        strategy = select_strategy(
            classification,
            has_kb=bool(collection_name),
            graph_available=graph_available,
        )
    if not strategy:
        strategy = "agent" if collection_name else "direct"

    logger.info(f"Chat strategy = {strategy} (kb={bool(collection_name)})")

    # 7. 分发
    if strategy == "multi_agent":
        return await _handle_multi_agent_mode(
            request, conversation_id, collection_name, history, conv_service, db, ab_ctx,
            user_id=current_user.id, memory_block=memory_block)
    if strategy in ("graph",):
        return await _handle_graph_mode(
            request, conversation_id, collection_names[0] if collection_names else None,
            history, vector_store, conv_service, db, ab_ctx,
            user_id=current_user.id, memory_block=memory_block, summary=summary)
    if strategy in ("direct", "web"):
        return await _handle_direct_mode(
            request, conversation_id, history, conv_service, db, ab_ctx,
            user_id=current_user.id, memory_block=memory_block, summary=summary)
    if strategy in ("naive", "rag"):
        return await _handle_rag_mode(
            request, conversation_id, collection_names, db, vector_store, conv_service, ab_ctx,
            user_id=current_user.id, memory_block=memory_block, summary=summary)

    # 默认 agent
    return await _handle_agent_mode(
        request, conversation_id, collection_names[0] if collection_names else None,
        history, conv_service, db, ab_ctx,
        user_id=current_user.id, memory_block=memory_block, summary=summary)


# ========== 策略：Agent（Phase 2） ==========

async def _handle_agent_mode(
    request: ChatRequest,
    conversation_id: str,
    collection_name: Optional[str],
    history: list,
    conv_service: ConversationService,
    db: AsyncSession,
    ab_ctx: Optional[dict] = None,
    user_id: str = None,
    memory_block: str = None,
    summary: str = None,
):
    from app.core.agent import run_agent_stream

    agent_cfg = request.agent_config

    async def event_generator():
        start_time = time.time()
        full_content = ""
        citations = []
        agent_trace = []

        try:
            history_messages = [{"role": m['role'], "content": m['content'] or ""} for m in history]
            # ── P2-8 对话摘要并入 agent 的 system_extra ──
            system_extra = memory_block or ""
            if summary:
                system_extra = (
                    f"以下是此前对话的摘要，供你参考以保持上下文连贯：\n{summary}\n\n"
                    + (memory_block or "")
                ).strip()

            async for event in run_agent_stream(
                question=request.message,
                kb_id=request.kb_id,
                collection_name=collection_name,
                messages=history_messages,
                model=request.model,
                temperature=request.temperature,
                max_retries=agent_cfg.max_retries if agent_cfg else 2,
                enable_web_search=agent_cfg.enable_web_search if agent_cfg else False,
                system_extra=system_extra or None,
            ):
                event_type = event.get("event", "")
                if event_type == "thinking":
                    agent_trace.append(json.loads(event["data"]))
                    yield event
                elif event_type == "chunk":
                    full_content += json.loads(event["data"]).get("text", "")
                    yield event
                elif event_type == "done":
                    # 内部 done 仅用于收集数据，不向客户端透传（避免与下方统一 done 重复）
                    data = json.loads(event["data"])
                    citations = data.get("citations", [])
                    if not full_content:
                        full_content = data.get("generation", "")
                else:
                    yield event
            # 统一发送最终 done（携带 conversation_id，供前端持久化对话）
            yield {"event": "done", "data": json.dumps({
                "conversation_id": conversation_id,
                "generation": full_content,
                "citations": citations,
                "agent_trace": agent_trace,
            })}
        except Exception as e:
            logger.error(f"Agent chat error: {e}", exc_info=True)
            yield {"event": "error", "data": json.dumps({"error": f"Agent 处理请求时出错：{str(e)}"})}
            return

        await _save_and_log(
            conv_service, db=db, conversation_id=conversation_id,
            content=full_content, citations=citations, agent_trace=agent_trace,
            model_name=request.model, start_time=start_time,
            request=request, ab_ctx=ab_ctx, user_id=user_id,
        )

    return EventSourceResponse(event_generator())


# ========== 策略：朴素向量 RAG（Phase 1 + P1 可靠性） ==========

async def _handle_rag_mode(
    request: ChatRequest,
    conversation_id: str,
    collection_names: list,
    db: AsyncSession,
    vector_store: VectorStoreManager,
    conv_service: ConversationService,
    ab_ctx: Optional[dict] = None,
    user_id: str = None,
    memory_block: str = None,
    summary: str = None,
):
    pipeline = _create_pipeline(db, vector_store)

    async def event_generator():
        start_time = time.time()
        full_content = ""
        citations = []
        tokens_input = 0
        tokens_output = 0
        faithfulness_warning = False
        cached = False

        try:
            context = ""
            use_docs = False
            refusal = False

            # ── P2-6 语义缓存：近似问题直接复用「检索+生成」结果 ──
            query_emb = None
            if settings.SEMANTIC_CACHE_ENABLED and request.strategy != "web":
                try:
                    query_emb = await asyncio.to_thread(embed_query, request.message)
                    _hit = await get_semantic_cache().get(query_emb)
                    if _hit:
                        cached = True
                        full_content = _hit["answer"]
                        citations = _hit.get("citations", [])
                        yield {"event": "thinking", "data": json.dumps({
                            "thought": f"命中语义缓存（相似度 {_hit['score']}），直接返回已生成答案"})}
                        yield {"event": "chunk", "data": json.dumps({"text": full_content})}
                        yield {"event": "done", "data": json.dumps({
                            "conversation_id": conversation_id,
                            "generation": full_content,
                            "citations": citations,
                            "cached": True,
                        })}
                        await _save_and_log(
                            conv_service, db=db, conversation_id=conversation_id,
                            content=full_content, citations=citations,
                            model_name=request.model, start_time=start_time,
                            request=request, ab_ctx=ab_ctx, user_id=user_id,
                        )
                        return
                except Exception as _e:
                    logger.warning(f"语义缓存查询失败，走常规链路: {_e}")
                    query_emb = None

            if collection_names:
                scope = "跨知识库" if len(collection_names) > 1 else "相关知识库"
                yield {"event": "thinking", "data": json.dumps({"thought": f"正在检索{scope}..."})}
                docs = await pipeline.retrieve_multi(collection_names, request.message)

                # ── P1-4 Corrective RAG：检索置信度分级 ──
                grade = await reliability.grade_retrieval(
                    request.message, docs, web_enabled=settings.WEB_SEARCH_ENABLED
                )
                yield {"event": "thinking", "data": json.dumps({
                    "thought": f"检索质量评估：{grade['reason']}"})}

                async def _proceed_with_docs():
                    """使用知识库检索结果作答（含引用与语义高亮）。"""
                    nonlocal use_docs, context, citations
                    use_docs = True
                    context = build_context(docs)
                    if not docs:
                        return
                    yield {"event": "tool_call", "data": json.dumps({
                        "tool": "retriever", "input": request.message,
                        "result": f"检索到 {len(docs)} 篇相关文档"})}
                    citations = [_build_citation(d, request.message) for d in docs[:8]]
                    # 语义级高亮（bge-m3 句向量）：优先用索引预存句向量（零句子 embed）
                    try:
                        _chroma_ids = [d["id"] for d in docs[:8]]
                        _cached_map = await _fetch_cached_sentences(db, _chroma_ids)
                        _cached_list = [_cached_map.get(cid) for cid in _chroma_ids]
                        _contents = [c["content"] for c in citations]
                        _hl = await asyncio.to_thread(
                            compute_semantic_highlights_batch, _contents, request.message, None, _cached_list
                        )
                        for _c, _h in zip(citations, _hl):
                            _c["highlights"] = _h
                    except Exception as _e:
                        logger.warning(f"Semantic highlight skipped: {_e}")

                if grade["decision"] == "refuse":
                    refusal = True
                elif grade["decision"] == "web" and settings.WEB_SEARCH_ENABLED:
                    web_results = scan_web_results(await run_web_search(request.message))
                    if web_results:
                        context = format_web_context(web_results)
                        citations = web_results_to_citations(web_results)
                        yield {"event": "tool_call", "data": json.dumps({
                            "tool": "web_search", "input": request.message,
                            "result": f"联网检索到 {len(web_results)} 条结果"})}
                    elif docs:
                        # 联网兜底无结果：回退到知识库文档作答，避免误拒答
                        yield {"event": "thinking", "data": json.dumps({
                            "thought": "联网检索无结果，回退到知识库文档作答"})}
                        async for _ev in _proceed_with_docs():
                            yield _ev
                    else:
                        refusal = True
                else:
                    # proceed：使用知识库文档
                    async for _ev in _proceed_with_docs():
                        yield _ev
            else:
                yield {"event": "thinking", "data": json.dumps({"thought": "未指定知识库，将直接回答..."})}

            # 拒答护栏（"我不知道"）
            if refusal:
                full_content = (
                    "抱歉，我在当前知识库中未找到与您问题相关的信息，无法据此作答。"
                    "如果您有其他问题，或希望我联网查找最新资料，欢迎继续提问。"
                )
                yield {"event": "chunk", "data": json.dumps({"text": full_content})}
            else:
                if pipeline.llm_client:
                    messages = build_rag_prompt(request.message, context)
                    # ── P2-8 注入对话长期摘要，保持跨轮上下文连贯 ──
                    if summary:
                        messages.insert(0, {"role": "system", "content":
                            f"以下是此前对话的摘要，供你参考以保持上下文连贯：\n{summary}"})
                    if memory_block:
                        messages.append({"role": "system", "content": memory_block})
                    tokens_input = sum(len(m["content"]) for m in messages) // 4
                    from litellm import acompletion
                    response = await acompletion(
                        model=request.model, messages=messages, temperature=request.temperature,
                        stream=True, api_key=settings.LITELLM_API_KEY, api_base=settings.LITELLM_API_BASE,
                    )
                    async for chunk in response:
                        delta = chunk.choices[0].delta if chunk.choices else None
                        if delta and delta.content:
                            full_content += delta.content
                            tokens_output += 1
                            yield {"event": "chunk", "data": json.dumps({"text": delta.content})}
                else:
                    full_content = context or "请在环境变量中配置 LITELLM_API_KEY 以启用 AI 回答。"
                    yield {"event": "chunk", "data": json.dumps({"text": full_content})}

            # ── P1-5 生成后忠实度校验 ──
            if not refusal and use_docs and full_content:
                try:
                    faith = await reliability.check_faithfulness(
                        request.message, full_content, context
                    )
                    if not faith["faithful"]:
                        faithfulness_warning = True
                        warn = "\n\n⚠️ 提示：以上回答可能与检索内容存在出入，请谨慎参考来源。"
                        full_content += warn
                        tokens_output += len(warn) // 4
                        logger.info(f"Faithfulness 校验未通过：{faith['reason']}")
                except Exception as _e:
                    logger.warning(f"Faithfulness 校验异常: {_e}")

            # ── P2-6 写入语义缓存（仅知识库命中路径，联网/拒答不缓存）──
            if use_docs and query_emb is not None and full_content and not refusal:
                try:
                    await get_semantic_cache().put(
                        query_emb, full_content, citations, {"collections": collection_names}
                    )
                except Exception as _e:
                    logger.warning(f"语义缓存写入失败: {_e}")

            # 统一发送最终 done（携带 conversation_id，供前端持久化对话）
            yield {"event": "done", "data": json.dumps({
                "conversation_id": conversation_id,
                "generation": full_content,
                "citations": citations,
                "faithfulness_warning": faithfulness_warning,
                "cached": cached,
            })}
        except Exception as e:
            logger.error(f"Chat error: {e}", exc_info=True)
            yield {"event": "error", "data": json.dumps({"error": f"处理请求时出错：{str(e)}"})}
            return

        await _save_and_log(
            conv_service, db=db, conversation_id=conversation_id,
            content=full_content, citations=citations,
            tokens_input=tokens_input, tokens_output=tokens_output,
            model_name=request.model, start_time=start_time,
            request=request, ab_ctx=ab_ctx, user_id=user_id,
        )

    return EventSourceResponse(event_generator())


# ========== 策略：GraphRAG 图增强（Phase 5） ==========

async def _handle_graph_mode(
    request: ChatRequest,
    conversation_id: str,
    collection_name: Optional[str],
    history: list,
    vector_store: VectorStoreManager,
    conv_service: ConversationService,
    db: AsyncSession,
    ab_ctx: Optional[dict] = None,
    user_id: str = None,
    memory_block: str = None,
    summary: str = None,
):
    async def event_generator():
        start_time = time.time()
        full_content = ""
        citations = []

        try:
            if not collection_name:
                yield {"event": "thinking", "data": json.dumps({"thought": "未指定知识库，GraphRAG 退化为直接回答..."})}
                docs = []
                context = ""
            else:
                yield {"event": "thinking", "data": json.dumps({"thought": "执行 GraphRAG 图增强检索..."})}
                docs = await _graph_retrieve(request.message, collection_name)
                context = build_context(docs, max_tokens=settings.CONTEXT_MAX_TOKENS)
                yield {"event": "tool_call", "data": json.dumps({
                    "tool": "graph_retriever",
                    "input": request.message,
                    "result": f"图增强召回 {len(docs)} 篇分片"})}
                citations = [_build_citation(d, request.message) for d in docs[:8]]
                # 语义级高亮（bge-m3 句向量）：优先用索引预存句向量（零句子 embed）
                try:
                    _chroma_ids = [d["id"] for d in docs[:8]]
                    _cached_map = await _fetch_cached_sentences(db, _chroma_ids)
                    _cached_list = [_cached_map.get(cid) for cid in _chroma_ids]
                    _contents = [c["content"] for c in citations]
                    _hl = await asyncio.to_thread(
                        compute_semantic_highlights_batch, _contents, request.message, None, _cached_list
                    )
                    for _c, _h in zip(citations, _hl):
                        _c["highlights"] = _h
                except Exception as _e:
                    logger.warning(f"Semantic highlight skipped: {_e}")

            # 生成
            messages = build_rag_prompt(request.message, context)
            if summary:
                messages.insert(0, {"role": "system", "content":
                    f"以下是此前对话的摘要，供你参考以保持上下文连贯：\n{summary}"})
            if memory_block:
                messages.append({"role": "system", "content": memory_block})
            if history:
                compressed = compress_history(history)
                if compressed:
                    messages.append({"role": "system", "content": f"对话历史：\n{compressed}"})
            from litellm import acompletion
            response = await acompletion(
                model=request.model, messages=messages, temperature=request.temperature,
                stream=True, api_key=settings.LITELLM_API_KEY, api_base=settings.LITELLM_API_BASE,
            )
            async for chunk in response:
                delta = chunk.choices[0].delta if chunk.choices else None
                if delta and delta.content:
                    full_content += delta.content
                    yield {"event": "chunk", "data": json.dumps({"text": delta.content})}

            # 统一发送最终 done（携带 conversation_id，供前端持久化对话）
            yield {"event": "done", "data": json.dumps({
                "conversation_id": conversation_id,
                "generation": full_content,
                "citations": citations,
            })}
        except Exception as e:
            logger.error(f"Graph mode error: {e}", exc_info=True)
            yield {"event": "error", "data": json.dumps({"error": f"GraphRAG 处理出错：{str(e)}"})}
            return

        await _save_and_log(
            conv_service, db=db, conversation_id=conversation_id,
            content=full_content, citations=citations,
            model_name=request.model, start_time=start_time,
            request=request, ab_ctx=ab_ctx, user_id=user_id,
        )

    return EventSourceResponse(event_generator())


# ========== 策略：多 Agent 协作（Phase 5） ==========

async def _handle_multi_agent_mode(
    request: ChatRequest,
    conversation_id: str,
    collection_name: Optional[str],
    history: list,
    conv_service: ConversationService,
    db: AsyncSession,
    ab_ctx: Optional[dict] = None,
    user_id: str = None,
    memory_block: str = None,
):
    from app.core.agent import run_multi_agent_stream

    async def event_generator():
        start_time = time.time()
        full_content = ""
        agent_trace = []

        try:
            history_messages = [{"role": m['role'], "content": m['content'] or ""} for m in history]
            async for event in run_multi_agent_stream(
                question=request.message,
                kb_id=request.kb_id,
                collection_name=collection_name,
                messages=history_messages,
                model=request.model,
                system_extra=memory_block,
            ):
                event_type = event.get("event", "")
                if event_type == "thinking":
                    agent_trace.append(json.loads(event["data"]))
                    yield event
                elif event_type == "chunk":
                    full_content += json.loads(event["data"]).get("text", "")
                    yield event
                elif event_type == "done":
                    # 内部 done 仅收集，不向客户端透传（避免与下方统一 done 重复）
                    continue
                else:
                    yield event
            # 统一发送最终 done（携带 conversation_id，供前端持久化对话）
            yield {"event": "done", "data": json.dumps({
                "conversation_id": conversation_id,
                "generation": full_content,
                "citations": [],
                "agent_trace": agent_trace,
            })}
        except Exception as e:
            logger.error(f"Multi-agent chat error: {e}", exc_info=True)
            yield {"event": "error", "data": json.dumps({"error": f"多 Agent 处理出错：{str(e)}"})}
            return

        await _save_and_log(
            conv_service, db=db, conversation_id=conversation_id,
            content=full_content, citations=[], agent_trace=agent_trace,
            model_name=request.model, start_time=start_time,
            request=request, ab_ctx=ab_ctx, user_id=user_id,
        )

    return EventSourceResponse(event_generator())


# ========== 策略：直接回答 / 外部知识（Phase 5 + P1-3 真实 Web 搜索） ==========

async def _handle_direct_mode(
    request: ChatRequest,
    conversation_id: str,
    history: list,
    conv_service: ConversationService,
    db: AsyncSession,
    ab_ctx: Optional[dict] = None,
    user_id: str = None,
    memory_block: str = None,
    summary: str = None,
):
    is_web = request.strategy == "web"

    async def event_generator():
        start_time = time.time()
        full_content = ""
        citations = []
        try:
            if is_web and settings.WEB_SEARCH_ENABLED:
                yield {"event": "thinking", "data": json.dumps({"thought": "正在联网检索最新信息..."})}
                web_results = scan_web_results(await run_web_search(request.message))
                if web_results:
                    context = format_web_context(web_results)
                    citations = web_results_to_citations(web_results)
                    yield {"event": "tool_call", "data": json.dumps({
                        "tool": "web_search", "input": request.message,
                        "result": f"联网检索到 {len(web_results)} 条结果"})}
                    system_content = (
                        "你是智能问答助手。请基于下方【网络检索结果】回答用户问题，"
                        "并在回答中标注引用编号（如 [网页1]）。若检索结果不足以回答，请如实说明。"
                    )
                    messages = [
                        {"role": "system", "content": system_content},
                        {"role": "user", "content": f"网络检索结果：\n{context}\n\n用户问题：{request.message}"},
                    ]
                else:
                    yield {"event": "thinking", "data": json.dumps({"thought": "联网检索无结果，转为通用回答..."})}
                    messages = [{"role": "system", "content": "你是智能问答助手，请直接回答用户问题。"}]
            else:
                note = "（外部知识模式）" if is_web else ""
                yield {"event": "thinking", "data": json.dumps({"thought": f"{note}无需检索，直接回答..."})}
                messages = [{"role": "system", "content": "你是智能问答助手，请直接回答用户问题。"}]

            if summary:
                messages.insert(0, {"role": "system", "content":
                    f"以下是此前对话的摘要，供你参考以保持上下文连贯：\n{summary}"})
            if memory_block:
                messages.append({"role": "system", "content": memory_block})
            if history:
                compressed = compress_history(history)
                if compressed:
                    messages.append({"role": "system", "content": f"对话历史：\n{compressed}"})
            if not is_web or not settings.WEB_SEARCH_ENABLED or not citations:
                messages.append({"role": "user", "content": request.message})

            from litellm import acompletion
            response = await acompletion(
                model=request.model, messages=messages, temperature=request.temperature,
                stream=True, api_key=settings.LITELLM_API_KEY, api_base=settings.LITELLM_API_BASE,
            )
            async for chunk in response:
                delta = chunk.choices[0].delta if chunk.choices else None
                if delta and delta.content:
                    full_content += delta.content
                    yield {"event": "chunk", "data": json.dumps({"text": delta.content})}

            # 统一发送最终 done（携带 conversation_id，供前端持久化对话）
            yield {"event": "done", "data": json.dumps({
                "conversation_id": conversation_id,
                "generation": full_content,
                "citations": citations,
            })}
        except Exception as e:
            logger.error(f"Direct mode error: {e}", exc_info=True)
            yield {"event": "error", "data": json.dumps({"error": f"处理出错：{str(e)}"})}
            return

        await _save_and_log(
            conv_service, db=db, conversation_id=conversation_id,
            content=full_content, citations=citations,
            model_name=request.model, start_time=start_time,
            request=request, ab_ctx=ab_ctx, user_id=user_id,
        )

    return EventSourceResponse(event_generator())


# ========== 公共：保存消息 + A/B 事件 ==========

async def _save_and_log(
    conv_service: ConversationService,
    db,
    conversation_id: str,
    content: str,
    citations: list = None,
    agent_trace: list = None,
    tokens_input: int = 0,
    tokens_output: int = 0,
    model_name: str = "",
    start_time: float = 0.0,
    request: ChatRequest = None,
    ab_ctx: Optional[dict] = None,
    user_id: Optional[str] = None,
):
    # L2: 输出侧提示词泄露检测（仅日志，不阻断）
    if settings.INJECTION_SCAN_ENABLED and content:
        if detect_prompt_leak(content):
            logger.warning(f"[注入扫描] 模型输出疑似泄露系统提示词 conversation={conversation_id}")

    latency_ms = int((time.time() - start_time) * 1000)
    if not tokens_input:
        tokens_input = len(request.message) // 4 if request else 0
    if not tokens_output:
        tokens_output = len(content) // 4

    await conv_service.add_message(
        conversation_id=conversation_id,
        role=MessageRole.assistant,
        content=content,
        citations=citations or [],
        agent_trace=agent_trace or [],
        tokens_input=tokens_input,
        tokens_output=tokens_output,
        latency_ms=latency_ms,
        model_name=model_name,
        user_id=user_id,
    )

    # A/B 事件上报
    if ab_ctx and db is not None:
        try:
            from app.db.models.ab_test import ABEvent
            db.add(ABEvent(
                experiment_id=ab_ctx["experiment_id"],
                variant_id=ab_ctx["variant_id"],
                event_type="response",
                conversation_id=conversation_id,
                latency_ms=latency_ms,
                tokens_input=tokens_input,
                tokens_output=tokens_output,
            ))
            await db.commit()
        except Exception as e:
            logger.warning(f"A/B 事件上报失败: {e}")

    # 触发异步记忆抽取（每轮对话后，按用户隔离；任务内会二次校验开关）
    if settings.MEMORY_ENABLED and user_id:
        try:
            from app.tasks.memory_tasks import extract_memory
            extract_memory.delay(user_id, conversation_id)
        except Exception as e:
            logger.warning(f"记忆抽取任务触发失败: {e}")

    # P2-8: 按轮数阈值触发对话长期摘要更新（best-effort，done 事件已下发故不阻塞用户感知）
    if settings.CONV_SUMMARY_ENABLED and conversation_id:
        try:
            _model = request.model if request else None
            await maybe_update_summary(db, conversation_id, _model)
        except Exception as e:
            logger.warning(f"对话摘要更新失败: {e}")


# ========== GraphRAG 检索辅助 ==========

async def _graph_retrieve(question: str, collection_name: str, k: int = 10) -> list[dict]:
    import asyncio
    from app.core.rag.embeddings import embed_query
    emb = await asyncio.to_thread(embed_query, question)
    vs = get_vector_store()

    async def _vs(q, n):
        return await asyncio.to_thread(vs.similarity_search, collection_name, emb, k=n)

    return await graph_augmented_search(collection_name, question, _vs, k=k, model=settings.DEFAULT_MODEL)


@router.get("/conversations")
async def list_conversations(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """获取对话列表（仅当前用户）"""
    conv_service = ConversationService(db)
    items, total = await conv_service.get_list(skip=skip, limit=limit, user_id=current_user.id)
    return {
        "items": [
            {
                "id": conv.id,
                "title": conv.title,
                "kb_id": conv.kb_id,
                "message_count": conv.message_count,
                "token_count": conv.token_count,
                "created_at": conv.created_at.isoformat(),
                "updated_at": conv.updated_at.isoformat(),
            }
            for conv in items
        ],
        "total": total,
    }


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """获取对话详情（含消息列表，按当前用户隔离）"""
    conv_service = ConversationService(db)
    conv = await conv_service.get_by_id(conversation_id, user_id=current_user.id)
    if not conv:
        raise HTTPException(status_code=404, detail="对话不存在")

    messages = await conv_service.get_messages(conversation_id, user_id=current_user.id)
    return {
        "id": conv.id,
        "title": conv.title,
        "kb_id": conv.kb_id,
        "message_count": conv.message_count,
        "token_count": conv.token_count,
        "created_at": conv.created_at.isoformat(),
        "updated_at": conv.updated_at.isoformat(),
        "messages": [
            {
                "id": msg.id,
                "role": msg.role.value,
                "content": msg.content,
                "citations": msg.citations or [],
                "agent_trace": msg.agent_trace or [],
                "tokens_input": msg.tokens_input,
                "tokens_output": msg.tokens_output,
                "latency_ms": msg.latency_ms,
                "model_name": msg.model_name,
                "created_at": msg.created_at.isoformat(),
            }
            for msg in messages
        ],
    }


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """删除对话（仅删除本人对话）"""
    conv_service = ConversationService(db)
    success = await conv_service.delete(conversation_id, user_id=current_user.id)
    if not success:
        raise HTTPException(status_code=404, detail="对话不存在")
    return {"message": "对话已删除"}
