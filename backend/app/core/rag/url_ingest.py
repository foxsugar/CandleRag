"""网页 URL 摄取（P2-10）：抓取网页并提取正文，复用文档处理流水线入库。

- 抓取：``httpx.AsyncClient``（复用已安装依赖）。
- 正文提取：优先 ``trafilatura``（高质量），回退 ``BeautifulSoup``，再回退正则去标签。
- 任何异常均抛出，由路由层转 HTTP 错误；不静默返回空内容。
"""
import logging
import re
from typing import Optional

from app.config.settings import settings

logger = logging.getLogger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


async def fetch_url_text(url: str) -> str:
    """抓取 URL 并返回提取后的纯文本正文。"""
    import httpx

    timeout = httpx.Timeout(settings.URL_INGEST_TIMEOUT)
    async with httpx.AsyncClient(
        timeout=timeout, follow_redirects=True, headers={"User-Agent": _USER_AGENT}
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        raw = resp.text
        ctype = resp.headers.get("content-type", "")

    if "text/markdown" in ctype or "text/plain" in ctype:
        return _clip(raw)

    text = _extract_with_trafilatura(raw, url) or _extract_with_bs(raw) or _strip_tags(raw)
    if not text.strip():
        raise ValueError("无法从该网页提取到正文内容（可能是纯脚本/登录页）")
    return _clip(text)


def _clip(text: str) -> str:
    return text[: settings.URL_INGEST_MAX_CHARS]


def _extract_with_trafilatura(html: str, url: str) -> Optional[str]:
    try:
        import trafilatura

        return trafilatura.extract(html, url=url, favor_precision=True) or None
    except Exception as e:
        logger.debug(f"trafilatura 不可用，回退: {e}")
        return None


def _extract_with_bs(html: str) -> Optional[str]:
    try:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside"]):
            tag.decompose()
        text = soup.get_text(separator="\n")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        return "\n".join(lines) or None
    except Exception as e:
        logger.debug(f"BeautifulSoup 不可用，回退: {e}")
        return None


def _strip_tags(html: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()
