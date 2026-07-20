"""Agent 自定义工具定义"""
import logging
from typing import Optional

from langchain_core.tools import tool

from app.core.rag.web_search import web_search as _web_search, format_web_context
from app.core.security.injection_scan import scan_web_results

logger = logging.getLogger(__name__)


def create_retriever_tool(retriever, collection_name: str):
    """创建知识库检索工具"""

    @tool
    def knowledge_search(query: str) -> str:
        """从知识库中检索相关文档。

        Args:
            query: 要搜索的查询文本
        """
        try:
            # 优先使用混合检索（向量 + BM25 融合），否则回退纯向量
            if hasattr(retriever, "hybrid_search"):
                docs = retriever.hybrid_search(
                    collection_name=collection_name,
                    query=query,
                    k=5,
                )
            else:
                docs = retriever.similarity_search(
                    collection_name=collection_name,
                    query=query,
                    k=5,
                )
            if not docs:
                return "未找到相关文档。"
            parts = []
            for i, d in enumerate(docs):
                content = d.get("content", d.get("document", ""))[:500]
                meta = d.get("metadata", {})
                src = meta.get("filename", meta.get("source", "未知"))
                parts.append(f"[来源{i+1}: {src}]\n{content}")
            return "\n\n---\n\n".join(parts)
        except Exception as e:
            logger.error(f"knowledge_search error: {e}")
            return f"检索出错：{str(e)}"

    return knowledge_search


@tool
async def web_search(query: str) -> str:
    """执行网络搜索，返回与查询相关的网页摘要。

    适用于需要最新资讯、实时数据或知识库未覆盖的通用知识。

    Args:
        query: 搜索查询
    """
    results = scan_web_results(await _web_search(query))

    if not results:
        return "（网络搜索未返回结果，可能未配置搜索服务或网络不可用。）"

    ctx = format_web_context(results)
    srcs = "；".join(r.get("url", "") for r in results if r.get("url"))
    return f"网络搜索结果：\n{ctx}\n\n来源：{srcs}"


# 默认工具集
DEFAULT_TOOLS = [
    web_search,
]
