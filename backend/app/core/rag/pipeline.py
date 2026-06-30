"""基础 RAG Pipeline（无 Agent，Phase 1）"""
import logging
import time
from typing import AsyncGenerator, List, Optional, Tuple

from app.core.rag.context_builder import build_context, build_rag_prompt
from app.core.rag.retriever import ChromaRetriever
from app.db.vector_store import VectorStoreManager

logger = logging.getLogger(__name__)


class RAGPipeline:
    """基础 RAG 问答流水线"""

    def __init__(
        self,
        retriever: ChromaRetriever,
        vector_store: VectorStoreManager,
        llm_client=None,
    ):
        self.retriever = retriever
        self.vector_store = vector_store
        self.llm_client = llm_client

    async def retrieve(
        self,
        query: str,
        collection_name: str,
        k: int = 10,
        filter: Optional[dict] = None,
    ) -> List[dict]:
        """检索阶段：从 Chroma 检索相关文档"""
        try:
            results = await self._async_embed_and_search(
                query, collection_name, k, filter
            )
            logger.info(f"Retrieved {len(results)} documents from '{collection_name}'")
            return results
        except Exception as e:
            logger.error(f"Retrieval failed: {e}")
            return []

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
        # fallback: 使用 langchain embedding function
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
            response = await self._call_llm(messages, model, temperature)
            tokens_input = sum(len(m["content"]) for m in messages) // 4
            tokens_output = len(response) // 4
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

    async def _call_llm(self, messages: list, model: str, temperature: float) -> str:
        """调用 LLM（非流式）"""
        import asyncio

        def _sync_call():
            from litellm import completion
            response = completion(
                model=model,
                messages=messages,
                temperature=temperature,
            )
            return response.choices[0].message.content or ""

        return await asyncio.to_thread(_sync_call)

    async def _call_llm_stream(self, messages: list, model: str, temperature: float):
        """调用 LLM（流式）"""
        from litellm import acompletion

        response = await acompletion(
            model=model,
            messages=messages,
            temperature=temperature,
            stream=True,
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
        """完整 RAG 流程（非流式）"""
        start_time = time.time()

        # 1. 检索
        docs = await self.retrieve(question, collection_name, k, filter)

        # 2. 构建上下文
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
                "score": round(1 - doc.get("distance", 0), 4),
            })

        elapsed = int((time.time() - start_time) * 1000)

        return {
            "answer": answer,
            "citations": citations,
            "tokens_input": tokens_input,
            "tokens_output": tokens_output,
            "latency_ms": elapsed,
            "documents_count": len(docs),
        }
