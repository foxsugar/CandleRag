"""真实 Web 搜索 provider（P1-3：打通 web 策略 / Corrective RAG 联网兜底）

支持两种后端，通过 settings.WEB_SEARCH_PROVIDER 切换：
- "tavily" : Tavily Search API（需 TAVILY_API_KEY），返回质量高、结构化
- "searxng": 自托管 SearXNG 实例（需 SEARXNG_URL），免费、无需密钥

两者均返回统一结构：
    [{"title": str, "url": str, "snippet": str}, ...]

任何异常都会降级为空列表，调用方需自行决定兜底行为（直接回答 / 拒答）。
"""
import logging
from typing import List, Optional

import httpx

from app.config.settings import settings

logger = logging.getLogger(__name__)

SearchResult = dict  # {"title", "url", "snippet"}


async def web_search(query: str, max_results: Optional[int] = None) -> List[SearchResult]:
    """执行网络搜索，返回统一结构的搜索结果列表。

    Args:
        query: 搜索词
        max_results: 最大结果数（覆盖 settings.WEB_SEARCH_MAX_RESULTS）
    Returns:
        结果列表；失败/未配置时返回空列表（不抛异常）
    """
    if not settings.WEB_SEARCH_ENABLED:
        logger.info("Web 搜索未启用（WEB_SEARCH_ENABLED=False），跳过")
        return []

    provider = settings.WEB_SEARCH_PROVIDER
    n = max_results or settings.WEB_SEARCH_MAX_RESULTS
    try:
        if provider == "tavily":
            return await _search_tavily(query, n)
        if provider == "searxng":
            return await _search_searxng(query, n)
        logger.warning(f"未知 web 搜索 provider: {provider}，返回空结果")
        return []
    except Exception as e:
        logger.error(f"Web 搜索失败（provider={provider}）: {e}")
        return []


async def _search_tavily(query: str, n: int) -> List[SearchResult]:
    api_key = settings.TAVILY_API_KEY
    if not api_key:
        logger.warning("Tavily provider 未配置 TAVILY_API_KEY，返回空结果")
        return []
    payload = {
        "api_key": api_key,
        "query": query,
        "max_results": n,
        "search_depth": "basic",
        "include_answer": False,
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post("https://api.tavily.com/search", json=payload)
        resp.raise_for_status()
        data = resp.json()
    results = []
    for r in data.get("results", [])[:n]:
        results.append({
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "snippet": (r.get("content") or "").strip(),
        })
    logger.info(f"Tavily 返回 {len(results)} 条结果")
    return results


async def _search_searxng(query: str, n: int) -> List[SearchResult]:
    base = settings.SEARXNG_URL.rstrip("/")
    if not base:
        logger.warning("SearXNG provider 未配置 SEARXNG_URL，返回空结果")
        return []
    params = {"q": query, "format": "json", "limit": n}
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(f"{base}/search", params=params)
        resp.raise_for_status()
        data = resp.json()
    results = []
    for r in data.get("results", [])[:n]:
        results.append({
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "snippet": (r.get("content") or "").strip(),
        })
    logger.info(f"SearXNG 返回 {len(results)} 条结果")
    return results


def format_web_context(results: List[SearchResult], max_chars: int = 1500) -> str:
    """将搜索结果拼为供 LLM 消费的上下文文本。"""
    if not results:
        return ""
    parts = []
    for i, r in enumerate(results, 1):
        snippet = (r.get("snippet") or "")[:max_chars]
        parts.append(f"[网页{i}] {r.get('title', '')}\nURL: {r.get('url', '')}\n{snippet}")
    return "\n\n".join(parts)


def web_results_to_citations(results: List[SearchResult]) -> List[dict]:
    """将搜索结果转为与知识库引用同构的引用列表（供前端展示）。"""
    return [
        {
            "chunk_id": r.get("url", f"web_{i}"),
            "content": (r.get("snippet") or "")[:300],
            "document": r.get("title", "网页结果"),
            "url": r.get("url", ""),
            "page": None,
            "file_type": "web",
            "source_level": "web",
            "score": None,
        }
        for i, r in enumerate(results)
    ]
