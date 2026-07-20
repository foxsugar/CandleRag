"""基础 RAG Pipeline（Phase 3：集成重排序器 + LangFuse 追踪）"""
import logging
import time
from typing import AsyncGenerator, List, Optional, Tuple

from app.config.settings import settings
from app.core.rag.context_builder import build_context, build_rag_prompt, compress_context_sliding_window
from app.core.rag.retriever import ChromaRetriever
from app.core.rag.reranker import get_reranker
from app.core.rag.langfuse_tracing import get_litellm_callbacks
from app.db.vector_store import VectorStoreManager

logger = logging.getLogger(__name__)


class RAGPipeline:
    """基础 RAG 问答流水线（Phase 3：支持重排序与上下文压缩）"""

    def __init__(
        self,
        retriever: ChromaRetriever,
        vector_store: VectorStoreManager,
        llm_client=None,
        use_reranker: bool = True,
        use_context_compression: bool = True,
        use_hybrid: Optional[bool] = None,
        db=None,
    ):
        self.retriever = retriever
        self.vector_store = vector_store
        self.llm_client = llm_client
        self.db = db  # L4: 可选，用于检索时过滤被标记(is_flagged)的文档
        self.use_reranker = use_reranker
        self.use_context_compression = use_context_compression
        # 混合检索默认跟随全局开关；若检索器不支持则自动回退纯向量
        self.use_hybrid = (
            settings.HYBRID_ENABLED if use_hybrid is None else use_hybrid
        ) and retriever is not None and hasattr(retriever, "hybrid_search")

    async def retrieve(
        self,
        query: str,
        collection_name: str,
        k: int = 15,
        filter: Optional[dict] = None,
    ) -> List[dict]:
        """检索阶段：混合检索（向量+BM25）相关文档 + 重排序"""
        try:
            import asyncio

            # 混合检索优先；否则回退纯向量检索
            if self.use_hybrid:
                try:
                    results = await asyncio.to_thread(
                        self.retriever.hybrid_search,
                        collection_name=collection_name,
                        query=query,
                        k=k,
                        filter=filter,
                    )
                except Exception as e:
                    logger.warning(f"Hybrid search failed, fallback to pure vector: {e}")
                    retrieve_k = max(k * 2, 15) if self.use_reranker else k
                    results = await self._async_embed_and_search(
                        query, collection_name, retrieve_k, filter
                    )
            else:
                retrieve_k = max(k * 2, 15) if self.use_reranker else k
                results = await self._async_embed_and_search(
                    query, collection_name, retrieve_k, filter
                )

            # Phase 3: 重排序
            if self.use_reranker and results:
                reranker = get_reranker()
                results = reranker.rerank(query, results, top_k=k)
                logger.info(f"Reranked {len(results)} results for query")

            logger.info(f"Retrieved {len(results)} documents from '{collection_name}'")

            # L4: 过滤被标记(is_flagged)的文档（管理员已下架）
            if self.db is not None and results:
                try:
                    from sqlalchemy import select
                    from app.db.models.document import Document

                    _doc_ids = {
                        d.get("metadata", {}).get("document_id")
                        for d in results
                        if d.get("metadata", {}).get("document_id")
                    }
                    if _doc_ids:
                        _res = await self.db.execute(
                            select(Document.id).where(
                                Document.id.in_(_doc_ids), Document.is_flagged.is_(True)
                            )
                        )
                        _flagged = {r[0] for r in _res.all()}
                        if _flagged:
                            results = [
                                d for d in results
                                if d.get("metadata", {}).get("document_id") not in _flagged
                            ]
                            logger.info(f"L4: 已下架 {len(_flagged)} 个被标记文档的检索结果")
                except Exception as _e:
                    logger.warning(f"L4 flagged 过滤失败（跳过）: {_e}")

            return results
        except Exception as e:
            logger.error(f"Retrieval failed: {e}")
            return []

    async def retrieve_multi(
        self,
        collection_names: List[str],
        query: str,
        k: int = 15,
        filter: Optional[dict] = None,
    ) -> List[dict]:
        """跨知识库检索（P2-7）：从多个集合分别召回后合并，再做全局重排序。

        返回的每个 doc 额外带 ``kb_collection`` 字段，便于前端/引用溯源。
        """
        if not collection_names:
            return []
        if len(collection_names) == 1:
            return await self.retrieve(query, collection_names[0], k=k, filter=filter)

        import asyncio

        merged: List[dict] = []
        per_k = max(k, 8)  # 每库先多召回一些，合并后统一截断

        async def _one(coll: str):
            try:
                return await self.retrieve(query, coll, k=per_k, filter=filter)
            except Exception as e:
                logger.warning(f"跨库检索 {coll} 失败，跳过: {e}")
                return []

        results_per_coll = await asyncio.gather(*[_one(c) for c in collection_names])
        for coll, docs in zip(collection_names, results_per_coll):
            for d in docs:
                d = dict(d)
                d["kb_collection"] = coll
                merged.append(d)

        if not merged:
            return []

        # 全局重排序（跨库统一打分）
        if self.use_reranker:
            reranker = get_reranker()
            merged = reranker.rerank(query, merged, top_k=k)

        logger.info(
            f"跨库检索合并 {len(merged)} 篇（来自 {len(collection_names)} 个知识库）"
        )
        return merged

    async def _async_embed_and_search(
        self,
        query: str,
        collection_name: str,
        k: int,
        filter: Optional[dict],
    ) -> List[dict]:
        """异步嵌入并检索（同步转异步）"""
        import asyncio

        # 获取嵌入向量
        embedding = await asyncio.to_thread(
            self._get_embedding, query
        )

        # 向量检索
        results = await asyncio.to_thread(
            self.vector_store.similarity_search,
            collection_name=collection_name,
            query_embedding=embedding,
            k=k,
            where=filter,
        )
        return results

    def _get_embedding(self, text: str) -> List[float]:
        """获取文本的嵌入向量"""
        if hasattr(self.llm_client, 'embed') and self.llm_client is not None:
            try:
                return self.llm_client.embed(text)
            except Exception:
                pass
        if hasattr(self.retriever, 'embedding_function'):
            return self.retriever.embedding_function.embed_query(text)
        raise ValueError("No embedding function available")

    async def generate(
        self,
        question: str,
        context: str,
        model: str = "gpt-4o-mini",
        temperature: float = 0.7,
    ) -> Tuple[str, int, int]:
        """生成阶段：调用 LLM 生成回答（非流式）"""
        if not self.llm_client:
            return "LLM 客户端未配置，请检查 API Key 设置。", 0, 0

        messages = build_rag_prompt(question, context)

        try:
            response, tokens_input, tokens_output = await self._call_llm(
                messages, model, temperature
            )
            return response, tokens_input, tokens_output
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            return f"生成回答时出错：{str(e)}", 0, 0

    async def generate_stream(
        self,
        question: str,
        context: str,
        model: str = "gpt-4o-mini",
        temperature: float = 0.7,
    ) -> AsyncGenerator[str, None]:
        """生成阶段：流式输出"""
        if not self.llm_client:
            yield "LLM 客户端未配置，请检查 API Key 设置。"
            return

        messages = build_rag_prompt(question, context)

        try:
            async for chunk in self._call_llm_stream(messages, model, temperature):
                yield chunk
        except Exception as e:
            logger.error(f"LLM streaming call failed: {e}")
            yield f"\n\n[生成回答时出错：{str(e)}]"

    async def _call_llm(
        self, messages: list, model: str, temperature: float
    ) -> Tuple[str, int, int]:
        """调用 LLM（非流式），LangFuse 通过 litellm 原生回调全局追踪"""
        import asyncio
        from litellm import completion

        def _sync_call():
            # Phase 3: 集成 LangFuse Callbacks
            callbacks = get_litellm_callbacks()
            kwargs = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "api_key": settings.LITELLM_API_KEY,
                "api_base": settings.LITELLM_API_BASE,
            }
            if callbacks:
                kwargs["callbacks"] = callbacks
            response = completion(**kwargs)
            return response

        response = await asyncio.to_thread(_sync_call)
        content = response.choices[0].message.content or ""

        tokens_input = sum(len(m["content"]) for m in messages) // 4
        tokens_output = len(content) // 4

        # LangFuse 追踪已由 litellm 原生回调全局记录（含真实 token / 延迟）
        return content, tokens_input, tokens_output

    async def _call_llm_stream(self, messages: list, model: str, temperature: float):
        """调用 LLM（流式），集成 LangFuse 追踪"""
        from litellm import acompletion

        callbacks = get_litellm_callbacks()
        response = await acompletion(
            model=model,
            messages=messages,
            temperature=temperature,
            stream=True,
            api_key=settings.LITELLM_API_KEY,
            api_base=settings.LITELLM_API_BASE,
            callbacks=callbacks if callbacks else None,
        )

        async for chunk in response:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield delta.content

    async def run(
        self,
        question: str,
        collection_name: str,
        model: str = "gpt-4o-mini",
        temperature: float = 0.7,
        k: int = 10,
        filter: Optional[dict] = None,
        history: Optional[List[dict]] = None,
    ) -> dict:
        """完整 RAG 流程（非流式），集成重排序和上下文压缩"""
        start_time = time.time()

        # 1. 检索 + 重排序
        docs = await self.retrieve(question, collection_name, k, filter)

        # 2. Phase 3: 使用滑动窗口压缩构建上下文（如果启用）
        if self.use_context_compression:
            context = compress_context_sliding_window(docs, question)
        else:
            context = build_context(docs)

        # 3. 生成回答
        answer, tokens_input, tokens_output = await self.generate(
            question, context, model, temperature
        )

        # 4. 构建引用
        citations = []
        for doc in docs[:5]:
            meta = doc.get("metadata", {})
            citations.append({
                "chunk_id": doc.get("id", ""),
                "content": doc.get("document", doc.get("content", ""))[:200],
                "document": meta.get("filename", meta.get("source", "未知")),
                "page": meta.get("page", meta.get("page_num")),
                "score": round(doc.get("rerank_score", 1 - doc.get("distance", 0)), 4),
            })

        elapsed = int((time.time() - start_time) * 1000)

        result = {
            "answer": answer,
            "citations": citations,
            "tokens_input": tokens_input,
            "tokens_output": tokens_output,
            "latency_ms": elapsed,
            "documents_count": len(docs),
            "use_reranker": self.use_reranker,
            "use_context_compression": self.use_context_compression,
        }

        logger.info(
            f"RAG run complete: {len(docs)} docs, {len(answer)} chars, {elapsed}ms "
            f"(reranker={self.use_reranker}, compression={self.use_context_compression})"
        )
        return result
