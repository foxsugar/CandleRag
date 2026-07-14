"""上下文构建模块：将检索结果组合为 LLM 上下文（Phase 3：滑动窗口压缩 + 历史压缩）"""
import logging
from typing import List, Optional

from langchain_core.messages import BaseMessage

logger = logging.getLogger(__name__)


def _normalize_message(msg) -> tuple:
    """将 dict 或 LangChain BaseMessage 统一为 (role, content) 元组。

    - dict 形式: {"role": "user"|"assistant", "content": "..."}
    - LangChain BaseMessage: HumanMessage/AIMessage 等，含 .type 与 .content 属性
    """
    # LangChain BaseMessage（非 dict，带有 .content 属性）
    if isinstance(msg, BaseMessage):
        msg_type = getattr(msg, "type", "")
        role = "user" if msg_type in ("human", "user") else "assistant"
        content = msg.content
        # 多模态 content 可能是 list，提取文本部分
        if isinstance(content, list):
            parts = []
            for part in content:
                if isinstance(part, dict):
                    parts.append(part.get("text", ""))
                else:
                    parts.append(str(part))
            content = " ".join(p for p in parts if p)
        return role, content

    # dict 形式
    role = msg.get("role", "")
    content = msg.get("content", "")
    return role, content


# ── 基础上下文构建 ──────────────────────────────────────────────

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


# ── Phase 3: 滑动窗口上下文压缩 ─────────────────────────────────

def compress_context_sliding_window(
    documents: List[dict],
    query: str,
    max_tokens: int = 3000,
    window_size: int = 300,      # 每个窗口保留的字符数
    stride: int = 150,           # 窗口滑动步长
    include_metadata: bool = True,
) -> str:
    """滑动窗口上下文压缩

    为每个文档切片提取与查询最相关的窗口段落，而非使用完整切片，
    可有效减少上下文长度噪音，提升 LLM 回答质量。

    Args:
        documents: 重排序后的文档列表
        query: 用户查询，用于计算相关性
        max_tokens: 上下文最大 token 数
        window_size: 每个窗口保留的字符数
        stride: 窗口滑动步长
        include_metadata: 是否在上下文中包含元数据

    Returns:
        压缩后的上下文文本
    """
    if not documents:
        return ""

    char_limit = max_tokens * 4
    compressed_chunks = []
    total_chars = 0

    for doc in documents:
        content = doc.get("content", doc.get("document", ""))
        meta = doc.get("metadata", {})

        # 对每个文档提取最相关的窗口
        best_window = _extract_best_window(content, query, window_size, stride)

        if include_metadata and meta:
            source = meta.get("source", meta.get("filename", "未知来源"))
            page = meta.get("page", meta.get("page_num", ""))
            header = f"[来源: {source}"
            if page:
                header += f" | 第{page}页"
            header += "]\n"
            chunk_text = f"{header}{best_window}"
        else:
            chunk_text = best_window

        if total_chars + len(chunk_text) > char_limit:
            remaining = char_limit - total_chars
            if remaining > 100:
                compressed_chunks.append(chunk_text[:remaining])
            break

        compressed_chunks.append(chunk_text)
        total_chars += len(chunk_text)

    context = "\n\n---\n\n".join(compressed_chunks)
    logger.info(
        f"Sliding-window compressed {len(documents)} docs -> {len(compressed_chunks)} windows, "
        f"{total_chars} chars"
    )
    return context


def _extract_best_window(
    text: str,
    query: str,
    window_size: int = 300,
    stride: int = 150,
) -> str:
    """从文本中提取与查询最相关的窗口段落

    使用简单的关键词命中评分，无需额外模型调用。
    """
    if len(text) <= window_size:
        return text

    # 提取查询中的关键词（去停用词）
    query_words = set(
        w.lower().strip("，。、！？；：""''（）【】《》")
        for w in query.split()
        if len(w) > 1
    )
    if not query_words:
        return text[:window_size]

    best_score = -1
    best_start = 0

    for start in range(0, max(len(text) - window_size + 1, 1), stride):
        window = text[start:start + window_size]
        score = sum(1 for word in query_words if word in window.lower())
        if score > best_score:
            best_score = score
            best_start = start

    # 在窗口前后添加省略号
    result = ""
    if best_start > 0:
        result += "..."
    result += text[best_start:best_start + window_size]
    if best_start + window_size < len(text):
        result += "..."

    return result


# ── Phase 3: 多轮对话历史压缩 ───────────────────────────────────

def compress_history(
    history: List[dict],
    max_rounds: int = 4,
    max_tokens: int = 1000,
) -> str:
    """压缩多轮对话历史，保留关键信息

    对较长的对话历史进行压缩，保留最近的轮次并总结较早的对话。
    用于多轮对话优化，以减少 token 消耗并保持上下文相关性。

    Args:
        history: 历史消息列表，格式 [{"role": "user"|"assistant", "content": "..."}, ...]
        max_rounds: 保留的完整对话轮次
        max_tokens: 压缩后的最大 token 数

    Returns:
        压缩后的历史文本
    """
    if not history:
        return ""

    char_limit = max_tokens * 4

    # 如果历史较短，直接拼接
    if len(history) <= max_rounds * 2:
        result = _format_history(history)
        if len(result) <= char_limit:
            return result

    # 保留最近几轮
    recent = history[-(max_rounds * 2):]
    early = history[:-(max_rounds * 2)] if len(history) > max_rounds * 2 else []

    recent_text = _format_history(recent)
    compressed_parts = []

    if early:
        # 对早期历史做摘要
        summary = _summarize_early_history(early)
        if summary:
            compressed_parts.append(f"[历史摘要]: {summary}")

    compressed_parts.append(recent_text)

    result = "\n\n".join(compressed_parts)

    # 如果仍然超过长度限制，截断
    if len(result) > char_limit:
        result = result[-char_limit:]

    logger.info(
        f"Compressed history: {len(history)} msgs -> {len(result)} chars "
        f"({len(early)} early msgs summarized, {len(recent)} recent msgs kept)"
    )
    return result


def _format_history(history: List) -> str:
    """格式化历史消息为文本（兼容 dict 与 LangChain BaseMessage）"""
    lines = []
    for msg in history:
        role, content = _normalize_message(msg)
        role_label = "用户" if role in ("user", "human") else "助手"
        content = (content or "")[:1000]  # 单条消息截断
        if content:
            lines.append(f"{role_label}: {content}")
    return "\n".join(lines)


def _summarize_early_history(early_msgs: List) -> str:
    """对早期对话历史做摘要"""
    if not early_msgs:
        return ""

    # 提取关键信息：用户的问题主题
    topics = set()
    for msg in early_msgs:
        role, content = _normalize_message(msg)
        if role in ("user", "human"):
            content = (content or "")[:200]
            if content:
                # 提取第一句或前 50 字符作为主题
                topic = content.split("。")[0][:80]
                topics.add(topic)

    if not topics:
        return ""

    topic_list = list(topics)
    if len(topic_list) <= 3:
        return "用户之前询问了：" + "；".join(topic_list)
    else:
        return f"用户之前讨论了 {len(topic_list)} 个话题，包括：{topic_list[0]}、{topic_list[1]} 等。"


def build_agent_prompt_with_history(
    question: str,
    context: str,
    history: Optional[List[dict]] = None,
    system_prompt: Optional[str] = None,
) -> List[dict]:
    """构建带压缩历史的 Agent prompt

    Phase 3: 结合上下文压缩和历史压缩构建完整的 prompt，用于 Agent 生成节点。

    Args:
        question: 当前用户问题
        context: 检索到的上下文（已压缩）
        history: 历史消息列表
        system_prompt: 可选的 system prompt

    Returns:
        消息列表，可用于 LLM 调用
    """
    default_system = (
        "你是一个智能问答助手。请根据提供的知识库文档和对话历史回答问题。\n"
        "要求：\n"
        "1. 优先基于文档内容回答，不要编造信息\n"
        "2. 引用来源时使用 [来源N] 格式\n"
        "3. 如果文档信息不足，诚实说明并尽力给出建议\n"
        "4. 回答要简洁、准确、友好\n"
        "5. 使用中文回答"
    )

    messages = [{"role": "system", "content": system_prompt or default_system}]

    # 添加压缩后的历史
    if history:
        compressed_hist = compress_history(history)
        if compressed_hist:
            messages.append({"role": "system", "content": f"对话历史：\n{compressed_hist}"})

    # 添加上下文
    if context:
        messages.append({
            "role": "user",
            "content": f"请基于以下参考信息回答问题。\n\n参考信息：\n{context}\n\n问题：{question}",
        })
    else:
        messages.append({"role": "user", "content": question})

    logger.info(
        f"Built agent prompt: {len(messages)} msgs, "
        f"history={len(history or [])}, context_len={len(context)}"
    )
    return messages
