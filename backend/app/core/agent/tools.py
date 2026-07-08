"""Agent 自定义工具定义"""
import logging
from typing import Optional

from langchain_core.tools import tool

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
def web_search(query: str) -> str:
    """执行网络搜索（Phase 2 预留，返回提示）。

    Args:
        query: 搜索查询
    """
    return (
        f"[Web Search 暂未启用] 已记录搜索请求：「{query}」。"
        "网络搜索功能将在下一阶段接入。"
    )


# 默认工具集
DEFAULT_TOOLS = [
    web_search,
]
