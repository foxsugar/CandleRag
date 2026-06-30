"""上下文构建模块：将检索结果组合为 LLM 上下文"""
import logging
from typing import List, Optional

logger = logging.getLogger(__name__)


def build_context(
    documents: List[dict],
    max_tokens: int = 3000,
    include_metadata: bool = True,
) -> str:
    """将检索到的文档切片组合为上下文文本"""
    if not documents:
        return ""

    chunks = []
    total_chars = 0
    char_limit = max_tokens * 4  # 粗略估计：1 token ≈ 4 字符

    for doc in documents:
        content = doc.get("content", doc.get("document", ""))
        meta = doc.get("metadata", {})

        if include_metadata and meta:
            source = meta.get("source", meta.get("filename", "未知来源"))
            page = meta.get("page", meta.get("page_num", ""))
            header = f"[来源: {source}"
            if page:
                header += f" | 第{page}页"
            header += "]\n"
            chunk_text = f"{header}{content}"
        else:
            chunk_text = content

        if total_chars + len(chunk_text) > char_limit:
            # 超出长度限制，截断
            remaining = char_limit - total_chars
            if remaining > 100:
                chunks.append(chunk_text[:remaining])
            break

        chunks.append(chunk_text)
        total_chars += len(chunk_text)

    context = "\n\n---\n\n".join(chunks)
    logger.info(f"Built context with {len(chunks)} chunks, {total_chars} chars")
    return context


def build_rag_prompt(
    question: str,
    context: str,
    system_prompt: Optional[str] = None,
) -> List[dict]:
    """构建 RAG 问答的完整 prompt 消息列表"""
    default_system = (
        "你是一个智能问答助手，请基于提供的上下文信息回答问题。\n"
        "要求：\n"
        "1. 如果上下文中有相关信息，请优先使用并注明引用来源\n"
        "2. 如果上下文中没有足够信息，请明确告知用户\n"
        "3. 回答要简洁、准确、有条理\n"
        "4. 使用中文回答"
    )

    system = system_prompt or default_system

    messages = [
        {"role": "system", "content": system},
    ]

    if context:
        messages.append({
            "role": "user",
            "content": f"请基于以下参考信息回答问题。\n\n参考信息：\n{context}\n\n问题：{question}",
        })
    else:
        messages.append({"role": "user", "content": question})

    return messages
