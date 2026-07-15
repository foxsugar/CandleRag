"""混合 PDF 解析独立测试脚本

用法：
    cd backend
    python scripts/test_hybrid_parser.py                   # 自动生成合成 PDF（覆盖 规则/表格/扫描件 三类页面）
    python scripts/test_hybrid_parser.py path/to/x.pdf     # 测试真实 PDF
    python scripts/test_hybrid_parser.py --save-md out.md  # 同时导出 Markdown

说明：
    - 合成 PDF 第 1 页纯文本（应为 RULE）、第 2 页含表格线（RULE）、
      第 3 页为图片构成（无文本层，应为 OCR/VLM）。
    - 路由结果依赖 settings 中的阈值与开关；VLM 默认关闭时复杂页降级。
"""
import sys
import os
import argparse
import tempfile

# 确保 backend 目录在 sys.path，便于 import app
_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)


def build_sample_pdf(path: str):
    """用 reportlab + PIL 生成覆盖三类页面的合成 PDF（内容用英文避免字体编码问题）。"""
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from PIL import Image, ImageDraw

    W, H = A4  # 点单位 (width, height)

    # 生成"扫描件"图片（无文本层）：PIL 画字 -> 嵌入 PDF
    img = Image.new("RGB", (int(W), int(H)), "white")
    d = ImageDraw.Draw(img)
    lines = [
        "[This page is an image, no text layer -> simulates a scanned page]",
        "1. Hybrid parsing router test.",
        "2. This page should be classified as scan -> OCR or VLM.",
        "3. Tables/formulas inside image cannot be text-extracted.",
    ]
    y = 80
    for ln in lines:
        d.text((60, y), ln, fill="black")
        y += 60
    img_path = os.path.join(tempfile.gettempdir(), "_hybrid_sample_scan.png")
    img.save(img_path)

    c = canvas.Canvas(path, pagesize=A4)

    # ── 第 1 页：纯文本（应为 RULE）──
    c.setFont("Helvetica", 14)
    c.drawString(60, H - 80, "Page 1: Plain Text")
    text = (
        "This is a normal paragraph to verify the rule-based path. "
        "Hybrid parsing decides complexity per page, using the cheap rule "
        "method on simple pages so that expensive VLM calls stay minimal."
    )
    wrapped = [text[i:i + 60] for i in range(0, len(text), 60)]
    y = H - 120
    for ln in wrapped:
        c.drawString(60, y, ln)
        y -= 22
    c.showPage()

    # ── 第 2 页：含表格线（应为 RULE，验证表格提取）──
    c.setFont("Helvetica", 14)
    c.drawString(60, H - 80, "Page 2: With Table")
    x0, y0, x1, y1 = 60, H - 380, W - 60, H - 160
    rows, cols = 4, 3
    step_y = (y1 - y0) / rows
    step_x = (x1 - x0) / cols
    for i in range(rows + 1):
        yy = y0 + i * step_y
        c.line(x0, yy, x1, yy)
    for j in range(cols + 1):
        xx = x0 + j * step_x
        c.line(xx, y0, xx, y1)
    c.setFont("Helvetica", 10)
    c.drawString(x0 + 5, y1 - 15, "Metric")
    c.drawString(x0 + step_x + 5, y1 - 15, "Rule")
    c.drawString(x0 + 2 * step_x + 5, y1 - 15, "VLM")
    c.drawString(x0 + 5, y1 - step_y - 15, "Pages")
    c.drawString(x0 + step_x + 5, y1 - step_y - 15, "many")
    c.drawString(x0 + 2 * step_x + 5, y1 - step_y - 15, "few")
    c.showPage()

    # ── 第 3 页：扫描件图片（无文本层 -> OCR/VLM）──
    c.drawImage(img_path, 0, 0, width=W, height=H)
    c.showPage()

    c.save()
    return path


def main():
    ap = argparse.ArgumentParser(description="Hybrid PDF parsing test")
    ap.add_argument("pdf", nargs="?", help="PDF path to parse (default: auto-generate sample)")
    ap.add_argument("--save-md", help="Save parsed Markdown to this path")
    args = ap.parse_args()

    pdf_path = args.pdf
    if not pdf_path:
        pdf_path = os.path.join(tempfile.gettempdir(), "_hybrid_sample.pdf")
        build_sample_pdf(pdf_path)
        print(f"[info] Generated sample PDF: {pdf_path}")

    from app.core.rag.pdf_hybrid_parser import parse_pdf_hybrid

    result = parse_pdf_hybrid(pdf_path)

    print("\n===== Per-page routing =====")
    for p in result.pages:
        preview = p.markdown.replace("\n", " ")[:40]
        planned = p.planned_level.value if p.planned_level else "-"
        flag = "" if planned == p.level.value else f" (planned: {planned})"
        print(f"  Page {p.page_index:>2} | used: {p.level.value:<5} | chars: {p.char_count:>5}{flag} | {preview}")

    if not result.stats.get("vlm_enabled"):
        print("\n[tip] PDF_VLM_ENABLED=False：复杂页（表格/扫描件）已降级为规则/OCR。"
              "在 .env 设置 PDF_VLM_ENABLED=True 并安装 PyMuPDF 后可启用 VLM 路由。")

    print("\n===== Stats =====")
    for k, v in result.stats.items():
        print(f"  {k}: {v}")

    if args.save_md:
        with open(args.save_md, "w", encoding="utf-8") as f:
            f.write(result.markdown)
        print(f"\n[info] Markdown saved: {args.save_md}")


if __name__ == "__main__":
    main()
