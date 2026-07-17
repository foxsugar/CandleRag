"""分块策略模块（P0-2）：递归字符 / 语义 / 父子分块。

- recursive  : 按分隔符递归切分（默认，兼容旧行为）
- semantic   : 先按句切分，计算相邻句向量余弦相似度，在相似度骤降处断块，
               使每块语义内聚；embedding 不可用时自动回退 recursive
- parent_child: 先切大块(parent)作为最终返回内容，再切小块(child)用于精确检索，
               命中 child 后由检索端映射回 parent 内容（见 retriever._resolve_parents）
"""
import logging
import math
from typing import Callable, List, Optional, Tuple

logger = logging.getLogger(__name__)

DEFAULT_SEPARATORS = ["\n\n", "\n", "。", "！", "？", "，", " ", ""]


def _cosine(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def split_text_recursive(
    text: str,
    chunk_size: int = 512,
    chunk_overlap: int = 128,
    separators: Optional[List[str]] = None,
) -> List[str]:
    """将文本按指定分隔符递归切片（与旧实现保持一致）。"""
    if separators is None:
        separators = DEFAULT_SEPARATORS

    if not text:
        return []

    text = text.strip()
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + chunk_size, text_len)

        if end < text_len:
            best_pos = -1
            for sep in separators:
                pos = text.rfind(sep, start, end)
                if pos > best_pos:
                    best_pos = pos
                    if sep == "":
                        break
            if best_pos > start:
                end = best_pos + len(sep) if len(sep) > 0 else best_pos + 1

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        start = end - chunk_overlap if end < text_len else text_len

    return chunks


def split_text_semantic(
    text: str,
    chunk_size: int = 512,
    chunk_overlap: int = 128,
    separators: Optional[List[str]] = None,
    embed_fn: Optional[Callable[[List[str]], List[List[float]]]] = None,
    breakpoint_threshold: float = 0.3,
) -> List[str]:
    """语义分块：按句切分，在相邻句相似度骤降处断块，使每块语义内聚。

    embed_fn: 批量句向量函数 (texts)->vectors；为 None 或调用失败时回退 recursive。
    """
    from app.core.rag.highlight import _split_sentences

    sentences = _split_sentences(text)
    # 单句或无法编码时直接回退递归切分
    if len(sentences) <= 1:
        return split_text_recursive(text, chunk_size, chunk_overlap, separators)

    if embed_fn is None:
        return split_text_recursive(text, chunk_size, chunk_overlap, separators)

    try:
        embs = embed_fn(sentences)
    except Exception as e:
        logger.warning(f"Semantic chunk embedding failed, fallback to recursive: {e}")
        return split_text_recursive(text, chunk_size, chunk_overlap, separators)

    if len(embs) != len(sentences):
        return split_text_recursive(text, chunk_size, chunk_overlap, separators)

    # 相邻句余弦相似度
    sims = [_cosine(embs[i], embs[i + 1]) for i in range(len(embs) - 1)]

    # 组合成块：相似度骤降（< 阈值）或累积超长则断
    raw_chunks: List[str] = []
    cur = sentences[0]
    for i in range(1, len(sentences)):
        nxt = sentences[i]
        # 当前块已较大且再加一句会超尺寸 -> 先切
        if len(cur) + len(nxt) > chunk_size and len(cur) >= max(1, chunk_size // 2):
            raw_chunks.append(cur)
            cur = nxt
            continue
        # 语义断点：相邻句相似度低 -> 切
        if sims[i - 1] < breakpoint_threshold:
            raw_chunks.append(cur)
            cur = nxt
        else:
            cur += nxt
    if cur:
        raw_chunks.append(cur)

    # 后处理：超长块（罕见）再用递归切细
    out: List[str] = []
    for c in raw_chunks:
        if len(c) > chunk_size:
            out.extend(split_text_recursive(c, chunk_size, chunk_overlap, separators))
        else:
            out.append(c)
    return [c for c in out if c.strip()]


def split_parent_child(
    text: str,
    parent_size: int = 1024,
    child_size: int = 256,
    child_overlap: int = 64,
    separators: Optional[List[str]] = None,
) -> List[Tuple[str, List[str]]]:
    """父子分块：先切大块(parent)，每块再切小块(child)。

    返回 [(parent_text, [child_text, ...]), ...]
    """
    parents = split_text_recursive(
        text, parent_size, max(child_overlap, parent_size // 10), separators
    )
    result: List[Tuple[str, List[str]]] = []
    for p in parents:
        children = split_text_recursive(p, child_size, child_overlap, separators)
        if not children:
            children = [p]
        result.append((p, children))
    return result
