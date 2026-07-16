"""复杂 PDF 混合解析路由（规则 / 本地 OCR / 多模态 VLM 三级）

设计目标
--------
针对复杂 PDF（多栏、表格、公式、图表、扫描件、混合排版），
用「先便宜、后昂贵」的路由策略在**页面级**做解析，控制 VLM 调用成本：

    L0 规则解析（pdfplumber 文本 + 表格）        ← 绝大多数页停在这里（零额外成本）
        ↓ 质量校验不通过
    L1 本地 OCR（渲染整页 + PaddleOCR/Tesseract） ← 扫描件兜底
        ↓ 仍不达标 / 视觉复杂页
    L2 多模态 VLM（页面渲染图 → Markdown）        ← 仅复杂页调用，占比通常 <15%

判断「简单 / 复杂」的特征（解析前即可廉价获得）：
    - 是否存在文本层（无 → 扫描件，必须 OCR/VLM）
    - 图片面积占比（高 → 视觉复杂页）
    - 表格线数量（多 → 含表格，规则可能丢失）
    - 规则解析后的质量校验（文本严重不足 / 有表格线却未提取出表格 → 升级）

所有外部依赖均做容错：缺 PyMuPDF 则 VLM 不可用（降级 RULE/OCR），
未配置 VLM 模型则复杂页降级 RULE/OCR，模块始终可运行。
"""
import logging
import base64
import tempfile
import os
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Tuple, Optional

from app.config.settings import settings

logger = logging.getLogger(__name__)


class ParseLevel(str, Enum):
    RULE = "rule"   # L0: pdfplumber 文本 + 表格
    OCR = "ocr"     # L1: 渲染整页 + 本地 OCR（扫描件）
    VLM = "vlm"     # L2: 多模态大模型（视觉复杂页）


# ── 页面特征 ────────────────────────────────────────────────
@dataclass
class PageFeatures:
    page_index: int          # 0-based
    has_text_layer: bool     # 是否存在可提取文本层（False 即扫描件）
    text_char_count: int     # 文本字符数
    image_count: int         # 图片数量
    table_line_count: int    # 表格线（rects + lines）数量
    word_count: int          # 词数量
    text_area_ratio: float = 0.0   # 文本面积 / 页面面积
    image_area_ratio: float = 0.0  # 图片面积 / 页面面积


@dataclass
class PageParseResult:
    page_index: int          # 1-based，便于溯源
    level: ParseLevel        # 实际使用的解析级别
    planned_level: ParseLevel = None  # 原始路由意图（可能因依赖缺失而降级）
    markdown: str = ""
    char_count: int = 0


@dataclass
class HybridParseResult:
    markdown: str
    pages: List[PageParseResult] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    page_count: int = 0


# ── VLM 提示词 ──────────────────────────────────────────────
VLM_PROMPT = """你是一个 PDF 页面解析专家。请将提供的 PDF 页面转换为**结构化 Markdown**。

要求：
1. 完整保留标题层级（# / ## / ###）、列表、段落、表格。
2. 表格必须还原为 Markdown 表格（含表头分隔行 | --- |）。
3. 数学公式用 LaTeX 表示（行内 $...$，独立 $$...$$）。
4. 图片/图表：用 ![描述](image_placeholder) 占位，并在旁边用文字描述图中关键信息。
5. 保持原文阅读顺序，不要遗漏文字。
6. 只输出 Markdown 内容，不要任何解释或前后缀。"""


# ==================== 特征提取 ====================
def extract_features(page, page_index: int) -> PageFeatures:
    """从 pdfplumber 页面提取廉价特征，用于复杂度分类。"""
    # 不同 pdfplumber 版本中部分列表属性（如 words）可能不存在，统一容错
    chars = getattr(page, "chars", None) or []
    words = getattr(page, "words", None) or []
    images = getattr(page, "images", None) or []
    rects = getattr(page, "rects", None) or []
    lines = getattr(page, "lines", None) or []

    has_text = len(chars) > 0
    text_chars = sum(len(c.get("text", "")) for c in chars)

    pw = float(page.width or 0)
    ph = float(page.height or 0)
    page_area = pw * ph

    text_area = 0.0
    for c in chars:
        try:
            w = max(0.0, (c.get("x1", 0) or 0) - (c.get("x0", 0) or 0))
            h = max(0.0, (c.get("bottom", 0) or 0) - (c.get("top", 0) or 0))
            text_area += w * h
        except Exception:
            pass

    img_area = 0.0
    for im in images:
        try:
            w = float(im.get("width") or (im.get("x1", 0) or 0) - (im.get("x0", 0) or 0) or 0)
            h = float(im.get("height") or (im.get("bottom", 0) or 0) - (im.get("top", 0) or 0) or 0)
            img_area += w * h
        except Exception:
            pass

    text_area_ratio = min(1.0, text_area / page_area) if page_area else 0.0
    image_area_ratio = min(1.0, img_area / page_area) if page_area else 0.0
    table_line_count = len(rects) + len(lines)

    return PageFeatures(
        page_index=page_index,
        has_text_layer=has_text,
        text_char_count=text_chars,
        image_count=len(images),
        table_line_count=table_line_count,
        word_count=len(words),
        text_area_ratio=text_area_ratio,
        image_area_ratio=image_area_ratio,
    )


# ==================== 路由决策 ====================
def _vlm_available() -> bool:
    """VLM 是否可用：需开启开关 + 配置 API Key + 安装 PyMuPDF 用于渲染。"""
    if not settings.PDF_VLM_ENABLED:
        return False
    if not settings.LITELLM_API_KEY:
        logger.warning("PDF_VLM_ENABLED=True 但未配置 LITELLM_API_KEY，VLM 不可用")
        return False
    try:
        import fitz  # PyMuPDF，用于把页面渲染成图片
        return True
    except ImportError:
        logger.warning("PyMuPDF(fitz) 未安装，VLM 页面渲染不可用，复杂页将降级为规则/OCR")
        return False


def classify_page(feats: PageFeatures) -> ParseLevel:
    """根据特征决定初始解析级别。"""
    # 扫描件（无文本层）：优先 VLM，否则 OCR 兜底
    if not feats.has_text_layer:
        return ParseLevel.VLM if _vlm_available() else ParseLevel.OCR

    # 视觉复杂页（图片占比高或表格线多）：优先 VLM，否则规则
    if (feats.image_area_ratio >= settings.PDF_COMPLEX_IMAGE_RATIO
            or feats.table_line_count >= settings.PDF_COMPLEX_TABLE_LINES):
        return ParseLevel.VLM if _vlm_available() else ParseLevel.RULE

    # 简单数字页：规则解析
    return ParseLevel.RULE


# ==================== 各级解析实现 ====================
def parse_page_rule(page, feats: PageFeatures) -> Tuple[str, bool]:
    """L0：pdfplumber 文本 + 表格转 Markdown，并返回质量是否达标。"""
    text = page.extract_text() or ""
    table_md = _tables_to_markdown(page.extract_tables() or [])

    md = text.strip()
    if table_md:
        md = (md + "\n\n" + table_md).strip() if md else table_md

    ok = _rule_quality_ok(feats, md)
    return md, ok


def _rule_quality_ok(feats: PageFeatures, md: str) -> bool:
    """规则解析质量校验：决定是否升级到 VLM。"""
    md_stripped = md.strip()
    # 1) 有表格线却未提取出任何表格 → 表格丢失
    if feats.table_line_count > 10 and "|" not in md_stripped:
        return False
    # 2) 存在文本层但提取文本严重不足 → 可能乱序/漏提
    if feats.has_text_layer and len(md_stripped) < max(20, feats.text_char_count * 0.3):
        return False
    return True


def _tables_to_markdown(tables) -> str:
    """把 pdfplumber 提取的表格转换为 Markdown。"""
    blocks = []
    for table in tables:
        if not table:
            continue
        rows = [
            [(c or "").strip().replace("\n", " ") for c in row]
            for row in table
        ]
        if not rows:
            continue
        max_cols = max(len(r) for r in rows)
        lines = []
        for i, r in enumerate(rows):
            r = r + [""] * (max_cols - len(r))
            lines.append("| " + " | ".join(r) + " |")
            if i == 0:
                lines.append("| " + " | ".join(["---"] * max_cols) + " |")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def parse_page_ocr(file_path: str, page_index: int) -> str:
    """L1：把整页渲染为图片后用本地 OCR 提取文字（扫描件兜底）。"""
    try:
        import fitz
    except ImportError:
        logger.warning("PyMuPDF 未安装，无法渲染页面做 OCR")
        return ""

    tmp_path = None
    doc = None
    try:
        doc = fitz.open(file_path)
        page = doc[page_index]
        pix = page.get_pixmap(dpi=settings.PDF_OCR_DPI)
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_path = tmp.name
            pix.save(tmp_path)

        from app.core.rag.ocr_processor import get_ocr_processor
        text = get_ocr_processor().extract_text(tmp_path)
        return f"<!-- OCR 整页识别 -->\n{text}".strip()
    except Exception as e:
        logger.warning(f"OCR 解析第 {page_index + 1} 页失败: {e}")
        return ""
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except Exception:
                pass
        if doc is not None:
            doc.close()


def parse_page_vlm(file_path: str, page_index: int, feats: PageFeatures) -> str:
    """L2：把页面渲染为图片，调用多模态 VLM 输出 Markdown。"""
    try:
        import fitz
        from litellm import completion
    except ImportError:
        logger.warning("PyMuPDF / litellm 不可用，VLM 解析失败")
        return ""

    doc = None
    try:
        doc = fitz.open(file_path)
        page = doc[page_index]
        pix = page.get_pixmap(dpi=settings.PDF_VLM_DPI)
        img_b64 = base64.b64encode(pix.tobytes("png")).decode("utf-8")

        messages = [
            {"role": "system", "content": VLM_PROMPT},
            {"role": "user", "content": [
                {"type": "text", "text": f"请解析第 {page_index + 1} 页。"},
                {"type": "image_url", "image_url": {
                    "url": f"data:image/png;base64,{img_b64}"}},
            ]},
        ]
        resp = completion(
            model=settings.PDF_VLM_MODEL,
            messages=messages,
            temperature=0.0,
            max_tokens=settings.PDF_VLM_MAX_TOKENS,
            api_key=settings.LITELLM_API_KEY,
            api_base=settings.LITELLM_API_BASE,
        )
        return (resp.choices[0].message.content or "").strip()
    except Exception as e:
        logger.warning(f"VLM 解析第 {page_index + 1} 页失败: {e}")
        return ""
    finally:
        if doc is not None:
            doc.close()


# ==================== MinerU 后端（可选高质量 L0） ====================
@dataclass
class _MinerUOutput:
    """MinerU 解析结果：整篇 Markdown + 逐页 Markdown（用于切片溯源）。"""
    markdown: str
    pages: List[PageParseResult]   # 1-based 页码，含逐页 markdown


def _render_mineru_block(block: dict) -> str:
    """将 content_list.json 中的单个 block 渲染为 Markdown 片段。"""
    btype = block.get("type")
    if btype in ("text", "title"):
        return (block.get("text") or "").strip()
    if btype == "equation":
        tex = block.get("text") or ""
        return f"$${tex}$$" if tex else ""
    if btype == "table":
        # 优先 markdown 表格，其次 html
        return block.get("table_body") or block.get("html") or ""
    if btype == "image":
        path = block.get("img_path") or ""
        cap = block.get("caption") or ""
        return f"![{cap}]({path})" if path else (cap or "")
    return (block.get("text") or "").strip()


def _reconstruct_pages_from_content_list(content_list: list) -> List[PageParseResult]:
    """按 page_idx 分组重建逐页 Markdown（page_idx 为 0-based，转 1-based）。"""
    from collections import defaultdict
    grouped: dict = defaultdict(list)
    for block in content_list or []:
        pidx = block.get("page_idx", 0)
        rendered = _render_mineru_block(block)
        if rendered:
            grouped[pidx].append(rendered)
    pages = []
    for pidx in sorted(grouped.keys()):
        md = "\n\n".join(grouped[pidx])
        pages.append(PageParseResult(
            page_index=pidx + 1,
            level=ParseLevel.RULE,
            planned_level=ParseLevel.RULE,
            markdown=md,
            char_count=len(md),
        ))
    return pages


def _run_mineru(file_path: str) -> Optional[_MinerUOutput]:
    """调用 MinerU CLI 整文档解析，返回整篇 Markdown + 逐页 Markdown。失败返回 None。"""
    import subprocess
    import shutil
    import glob
    import json

    out_dir = tempfile.mkdtemp(prefix="mineru_")
    try:
        subprocess.run(
            ["mineru", "-p", file_path, "-o", out_dir, "-b", "pipeline"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",  # Windows 默认 gbk 解码会崩，强制 UTF-8
            errors="replace",
            timeout=settings.PDF_MINERU_TIMEOUT,
        )
        # 必须在清理目录前读取（MinerU 3.x 输出结构：out_dir/<pdf名>/auto/）
        md_files = glob.glob(os.path.join(out_dir, "**", "*.md"), recursive=True)
        cl_files = glob.glob(os.path.join(out_dir, "**", "*content_list.json"), recursive=True)
        if not md_files:
            logger.warning("MinerU 未产出 Markdown 文件")
            return None
        md_files.sort(key=lambda p: os.path.getsize(p), reverse=True)
        with open(md_files[0], encoding="utf-8") as f:
            full_md = f.read()

        # 用 content_list.json 重建逐页 markdown（含真实页码）
        pages: List[PageParseResult] = []
        if cl_files:
            cl_files.sort(key=lambda p: os.path.getsize(p), reverse=True)
            try:
                with open(cl_files[0], encoding="utf-8") as f:
                    content_list = json.load(f)
                pages = _reconstruct_pages_from_content_list(content_list)
            except Exception as e:
                logger.warning(f"解析 MinerU content_list 失败，退化为整篇切片: {e}")
                pages = []
        return _MinerUOutput(markdown=full_md, pages=pages)
    except FileNotFoundError:
        logger.error("未找到 mineru 命令，请先安装：pip install mineru")
        return None
    except subprocess.TimeoutExpired:
        logger.error(f"MinerU 解析超时（>{settings.PDF_MINERU_TIMEOUT}s）")
        return None
    except subprocess.CalledProcessError as e:
        logger.error(f"MinerU 执行失败: {getattr(e, 'stderr', '')[:500]}")
        return None
    except Exception as e:
        logger.error(f"读取 MinerU 输出失败: {e}")
        return None
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def _parse_with_mineru_backend(file_path: str) -> Optional[HybridParseResult]:
    """MinerU 后端：整文档高质量解析作为 L0。

    成功返回结果（逐页带 markdown 与页码）；失败返回 None，交由 pdfplumber 回退。
    """
    import pdfplumber

    out = _run_mineru(file_path)
    if out is None or not out.markdown.strip():
        return None

    # 页数统计：优先 pdfplumber，其次逐页结果
    try:
        with pdfplumber.open(file_path) as pdf:
            total = len(pdf.pages)
    except Exception:
        total = max([p.page_index for p in out.pages], default=0)

    # 用 MinerU content_list 重建的逐页 markdown（带真实页码）；缺失页补空
    pages_map = {p.page_index: p for p in out.pages}
    pages = [
        pages_map.get(
            i + 1,
            PageParseResult(
                page_index=i + 1, level=ParseLevel.RULE,
                planned_level=ParseLevel.RULE, markdown="", char_count=0,
            ),
        )
        for i in range(total)
    ]
    # 若 content_list 未产出逐页（pages 为空），退化为整篇单页切片
    if not out.pages:
        pages = [PageParseResult(
            page_index=1, level=ParseLevel.RULE, planned_level=ParseLevel.RULE,
            markdown=out.markdown, char_count=len(out.markdown),
        )]

    stats = {
        "page_count": total,
        "rule_pages": total,
        "ocr_pages": 0,
        "vlm_pages": 0,
        "vlm_enabled": settings.PDF_VLM_ENABLED,
        "rule_backend": "mineru",
        "vlm_call_ratio": 0.0,
    }
    logger.info(
        f"MinerU 解析完成: 共 {total} 页，输出 {len(out.markdown)} 字符，"
        f"逐页重建 {len(out.pages)} 页"
    )
    return HybridParseResult(markdown=out.markdown, pages=pages, stats=stats, page_count=total)


# ==================== 主入口 ====================
def parse_pdf_hybrid(file_path: str) -> HybridParseResult:
    """混合解析入口。

    - PDF_RULE_BACKEND="pdfplumber"（默认）：逐页路由（规则/OCR/VLM 三级）。
    - PDF_RULE_BACKEND="mineru"：用 MinerU 整文档高质量解析作为 L0，
      失败自动回退 pdfplumber 逐页流程。
    """
    backend = (settings.PDF_RULE_BACKEND or "pdfplumber").lower()
    if backend == "mineru":
        result = _parse_with_mineru_backend(file_path)
        if result is not None:
            return result
        logger.warning("MinerU 后端失败，回退 pdfplumber 后端")

    return _parse_pdfplumber_backend(file_path)


def _parse_pdfplumber_backend(file_path: str) -> HybridParseResult:
    """pdfplumber 逐页路由后端（原逻辑）。"""
    import pdfplumber

    pages: List[PageParseResult] = []
    counter = {ParseLevel.RULE: 0, ParseLevel.OCR: 0, ParseLevel.VLM: 0}

    with pdfplumber.open(file_path) as pdf:
        total = len(pdf.pages)
        for idx, page in enumerate(pdf.pages):
            feats = extract_features(page, idx)
            planned = classify_page(feats)
            level_used = planned
            md = ""

            # 先尝试 L0 规则解析
            if planned == ParseLevel.RULE:
                md, ok = parse_page_rule(page, feats)
                if not ok and _vlm_available():
                    level_used = ParseLevel.VLM

            # L2 VLM（含规则失败升级）
            if level_used == ParseLevel.VLM:
                md = parse_page_vlm(file_path, idx, feats)
                if not md and planned != ParseLevel.OCR:
                    # VLM 失败回退规则（仅当规则确有内容才改标级别）
                    md2, _ = parse_page_rule(page, feats)
                    if md2.strip():
                        md = md2
                        level_used = ParseLevel.RULE
                    # 否则保留 VLM 级别（标记为本应 VLM 但未解析出内容）

            # L1 OCR（扫描件）
            elif level_used == ParseLevel.OCR:
                md = parse_page_ocr(file_path, idx)
                if not md:
                    md2, _ = parse_page_rule(page, feats)
                    if md2.strip():
                        md = md2
                        level_used = ParseLevel.RULE
                    # 否则保留 OCR 级别（标记为本应 OCR 但未解析出内容）

            pages.append(PageParseResult(
                page_index=idx + 1,
                level=level_used,
                planned_level=planned,
                markdown=md,
                char_count=len(md),
            ))
            counter[level_used] += 1

    # 拼接全文，每页加溯源标记（便于评测时区分来源）
    body_parts = []
    for p in pages:
        marker = f"<!-- 第 {p.page_index} 页 · 解析方式: {p.level.value} -->"
        body_parts.append(f"{marker}\n\n{p.markdown}".strip())
    markdown = "\n\n---\n\n".join(body_parts)

    stats = {
        "page_count": total,
        "rule_pages": counter[ParseLevel.RULE],
        "ocr_pages": counter[ParseLevel.OCR],
        "vlm_pages": counter[ParseLevel.VLM],
        "vlm_enabled": settings.PDF_VLM_ENABLED,
        "rule_backend": "pdfplumber",
        "vlm_call_ratio": round(counter[ParseLevel.VLM] / total, 4) if total else 0.0,
    }
    logger.info(
        f"混合解析完成: 共 {total} 页 | 规则 {counter[ParseLevel.RULE]} "
        f"OCR {counter[ParseLevel.OCR]} VLM {counter[ParseLevel.VLM]}"
    )
    return HybridParseResult(markdown=markdown, pages=pages, stats=stats, page_count=total)
