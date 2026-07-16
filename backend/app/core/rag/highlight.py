"""在检索命中的片段文本中，计算与用户问题最相关的子串偏移，用于前端高亮。

策略（轻量、无额外依赖）：
- 候选词 = 完整问题 + 空白分词（长度 >= 2）
- 对无空格的查询（如中文），额外加入相邻 2-gram，提升命中覆盖率
- 大小写不敏感匹配，合并重叠区间，返回 [[start, end], ...]
"""


def compute_highlights(content: str, query: str) -> list:
    if not content or not query:
        return []
    q = query.strip()
    if len(q) < 2:
        return []

    import re

    terms: list[str] = [q]
    tokens = [t for t in re.split(r"\s+", q) if len(t) >= 2]
    terms.extend(tokens)

    # 无空格（如中文）时补充 2-gram，提升子串命中率
    if not any(c.isspace() for c in q):
        for i in range(len(q) - 1):
            terms.append(q[i : i + 2])

    lower = content.lower()
    spans: list[list[int]] = []
    seen: set = set()
    for term in terms:
        if len(term) < 2:
            continue
        tl = term.lower()
        start = 0
        while True:
            idx = lower.find(tl, start)
            if idx == -1:
                break
            end = idx + len(tl)
            key = (idx, end)
            if key not in seen:
                seen.add(key)
                spans.append([idx, end])
            start = end

    # 合并重叠 / 相邻区间
    spans.sort()
    merged: list[list[int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return merged


# ─────────────────────────────────────────────────────────────
# 语义级高亮（基于 bge-m3 句向量）
# 与 compute_highlights（字面子串匹配）互补：将片段切句后，用项目同款
# bge-m3 embedding 计算每句与用户问题的余弦相似度，超过阈值者整句高亮。
# embedding 函数懒加载并缓存；不可用时自动回退到字面高亮。
# ─────────────────────────────────────────────────────────────

import logging
import math
import re

logger = logging.getLogger(__name__)

_EMBEDDING_FN = None
_EMBEDDING_FAILED = False

# 中英文句末标点（保留标点，拼接后等于原文）
_SENT_RE = re.compile(r"([。！？!?；;\n]+)")


def _get_embedding_fn():
    """懒加载并缓存 bge-m3 embedding 函数（Ollama 本地服务）。"""
    global _EMBEDDING_FN, _EMBEDDING_FAILED
    if _EMBEDDING_FAILED:
        return None
    if _EMBEDDING_FN is not None:
        return _EMBEDDING_FN
    try:
        from langchain_ollama import OllamaEmbeddings
        from app.config.settings import settings as _settings

        _EMBEDDING_FN = OllamaEmbeddings(
            model=_settings.EMBEDDING_MODEL,
            base_url=_settings.OLLAMA_BASE_URL,
        )
    except Exception as e:  # Ollama 未启动 / 模型未拉取 → 标记失败，后续直接回退
        logger.warning(f"Semantic highlight embedding unavailable: {e}")
        _EMBEDDING_FAILED = True
        _EMBEDDING_FN = None
    return _EMBEDDING_FN


def _split_sentences(text: str) -> list:
    """按中英文句末标点切分，保留标点；拼接所有片段后等于原文。"""
    parts = _SENT_RE.split(text)
    sentences: list = []
    buf = ""
    for p in parts:
        buf += p
        if p and _SENT_RE.match(p):  # 该片段为标点分隔符
            if buf.strip():
                sentences.append(buf)
            buf = ""
    if buf.strip():
        sentences.append(buf)
    return [s for s in sentences if s.strip()]


def _cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _semantic_spans(text: str, query: str, q_emb, fn, threshold: float) -> list:
    """对单段文本计算语义高亮偏移区间。"""
    sentences = _split_sentences(text)
    if not sentences:
        return []
    try:
        s_embs = fn.embed_documents(sentences)
    except Exception:
        return compute_highlights(text, query)
    spans: list = []
    offset = 0
    for sent, emb in zip(sentences, s_embs):
        start = text.find(sent, offset)
        if start == -1:
            start = offset
        end = start + len(sent)
        if _cosine(q_emb, emb) >= threshold:
            spans.append([start, end])
        offset = end
    spans.sort()
    merged: list = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return merged


def compute_semantic_highlights(text: str, query: str, threshold: float = None) -> list:
    """语义级高亮：用 bge-m3 句向量计算 query 与各句相似度，高亮相关句。

    返回 [[start, end], ...] 偏移区间，可直接被前端 HighlightText 复用。
    embedding 不可用时回退到字面高亮。
    """
    if not text or not query:
        return []
    from app.config.settings import settings as _settings

    if threshold is None:
        threshold = _settings.SEMANTIC_HIGHLIGHT_THRESHOLD
    fn = _get_embedding_fn()
    if fn is None:
        return compute_highlights(text, query)
    try:
        q_emb = fn.embed_query(query)
        return _semantic_spans(text, query, q_emb, fn, threshold)
    except Exception as e:
        logger.warning(f"Semantic highlight failed, fallback to lexical: {e}")
        return compute_highlights(text, query)


def compute_semantic_highlights_batch(texts: list, query: str, threshold: float = None) -> list:
    """批量语义高亮（query 仅编码一次，所有句一次性编码），返回与 texts 等长的偏移列表。

    用于聊天接口一次性高亮多条引用，避免重复编码 query。
    """
    if not texts or not query:
        return [[] for _ in texts]
    from app.config.settings import settings as _settings

    if threshold is None:
        threshold = _settings.SEMANTIC_HIGHLIGHT_THRESHOLD
    fn = _get_embedding_fn()
    if fn is None:
        return [compute_highlights(t, query) for t in texts]
    try:
        q_emb = fn.embed_query(query)
        return [_semantic_spans(t, query, q_emb, fn, threshold) for t in texts]
    except Exception as e:
        logger.warning(f"Batch semantic highlight failed, fallback: {e}")
        return [compute_highlights(t, query) for t in texts]
