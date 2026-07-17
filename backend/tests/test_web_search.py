"""P1-3 / P2-10 相关：Web 搜索降级与格式化测试。"""
import asyncio

import app.core.rag.web_search as ws
from app.config.settings import settings


def test_web_search_no_key_returns_empty(monkeypatch):
    """无 API Key 时优雅降级为空列表（不抛异常）。"""
    monkeypatch.setattr(settings, "WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(settings, "WEB_SEARCH_PROVIDER", "tavily")
    monkeypatch.setattr(settings, "TAVILY_API_KEY", "")
    monkeypatch.setattr(settings, "SEARXNG_URL", "http://localhost:8080")

    result = asyncio.run(ws.web_search("测试问题"))
    assert isinstance(result, list)
    assert result == []


def test_format_web_context():
    res = [{"title": "标题A", "url": "http://a", "snippet": "摘要A"}]
    ctx = ws.format_web_context(res)
    assert "标题A" in ctx and "http://a" in ctx and "摘要A" in ctx


def test_web_results_to_citations():
    res = [{"title": "标题A", "url": "http://a", "snippet": "摘要A"}]
    cites = ws.web_results_to_citations(res)
    assert cites[0]["url"] == "http://a"
    assert cites[0]["document"] == "标题A"
    assert cites[0]["content"] == "摘要A"
    assert cites[0]["file_type"] == "web"
