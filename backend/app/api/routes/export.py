"""文档导出 API (Phase 4: 文档导出 PDF/Word)"""
import logging
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_user
from app.db.models.document import Document, DocumentStatus
from app.db.models.document_chunk import DocumentChunk
from app.config.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_user)])

# 确保导出目录存在
os.makedirs(settings.EXPORT_TEMP_DIR, exist_ok=True)


@router.get("/documents/{doc_id}/export")
async def export_document(
    doc_id: str,
    format: str = "txt",
    db: AsyncSession = Depends(get_db),
):
    """导出文档内容（支持 txt / md / pdf 格式）
    
    返回文件下载响应
    """
    # 获取文档
    result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    if doc.status not in (DocumentStatus.indexed, DocumentStatus.completed):
        raise HTTPException(status_code=400, detail="文档尚未处理完成，请稍后再试")

    # 获取切片内容
    result = await db.execute(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == doc_id)
        .order_by(DocumentChunk.chunk_index)
        .limit(settings.EXPORT_MAX_CHUNKS)
    )
    chunks = result.scalars().all()

    if not chunks:
        raise HTTPException(status_code=404, detail="文档切片内容为空")

    # 合并内容
    full_text = "\n\n".join(
        f"[切片 {c.chunk_index + 1}] {c.content}"
        for c in chunks
    )

    format = format.lower()
    ext = format

    if format == "pdf":
        # 使用 reportlab 生成 PDF
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import mm
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont

            # 注册中文字体（如果存在）
            font_name = "Helvetica"
            font_paths = [
                "C:/Windows/Fonts/msyh.ttc",          # 微软雅黑
                "C:/Windows/Fonts/simsun.ttc",         # 宋体
                "/System/Library/Fonts/PingFang.ttc",  # Mac 苹方
                "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            ]
            for fp in font_paths:
                if os.path.exists(fp):
                    try:
                        pdfmetrics.registerFont(TTFont("ChineseFont", fp))
                        font_name = "ChineseFont"
                        break
                    except Exception:
                        continue

            output_path = os.path.join(settings.EXPORT_TEMP_DIR, f"{doc_id}.pdf")
            doc_template = SimpleDocTemplate(
                output_path, pagesize=A4,
                topMargin=20*mm, bottomMargin=20*mm,
            )
            styles = getSampleStyleSheet()
            style = ParagraphStyle(
                "ExportStyle", fontName=font_name, fontSize=10,
                leading=14, spaceAfter=6,
            )
            title_style = ParagraphStyle(
                "TitleStyle", fontName=font_name, fontSize=14,
                leading=20, spaceAfter=12,
            )

            elements = [Paragraph(f"{doc.filename}", title_style), Spacer(1, 6*mm)]
            for c in chunks:
                text = c.content.replace("\n", "<br/>")
                elements.append(Paragraph(f"<b>[切片 {c.chunk_index + 1}]</b> {text}", style))
                elements.append(Spacer(1, 3*mm))

            doc_template.build(elements)

            return FileResponse(
                output_path,
                media_type="application/pdf",
                filename=f"{Path(doc.filename).stem}.pdf",
            )
        except ImportError:
            # reportlab 未安装，回退为 txt
            logger.warning("reportlab not installed, falling back to txt export")
            format = "txt"
            ext = "txt"
        except Exception as e:
            logger.error(f"PDF export failed: {e}")
            format = "txt"
            ext = "txt"

    if format in ("txt", "md"):
        output_path = os.path.join(settings.EXPORT_TEMP_DIR, f"{doc_id}.{ext}")
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(f"# {doc.filename}\n\n" if format == "md" else "")
            # 添加文档元数据
            f.write(f"来源文件: {doc.filename}\n")
            f.write(f"切片数量: {len(chunks)}\n")
            f.write(f"导出时间: {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 60 + "\n\n")
            f.write(full_text)

        media_type = "text/markdown" if format == "md" else "text/plain"
        return FileResponse(
            output_path,
            media_type=media_type,
            filename=f"{Path(doc.filename).stem}.{ext}",
        )

    raise HTTPException(status_code=400, detail=f"不支持的导出格式: {format}")


@router.get("/knowledge/{kb_id}/export")
async def export_knowledge_base(
    kb_id: str,
    format: str = "txt",
    db: AsyncSession = Depends(get_db),
):
    """导出知识库所有文档（支持 txt / md / pdf 格式）"""
    # 获取知识库信息
    from app.db.models.knowledge import KnowledgeBase
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
    kb = result.scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")

    # 获取所有已索引的文档
    result = await db.execute(
        select(Document)
        .where(
            Document.kb_id == kb_id,
            Document.status.in_([DocumentStatus.indexed, DocumentStatus.completed]),
        )
    )
    docs = result.scalars().all()

    if not docs:
        raise HTTPException(status_code=404, detail="知识库中没有已索引的文档")

    temp_dir = tempfile.mkdtemp(prefix="rag_export_")
    output_path = os.path.join(temp_dir, f"{kb.name}.{format}")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(f"# 知识库: {kb.name}\n\n" if format == "md" else f"知识库: {kb.name}\n\n")
        f.write(f"描述: {kb.description or '无'}\n")
        f.write(f"文档数量: {len(docs)}\n")
        f.write(f"导出时间: {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 60 + "\n\n")

        for doc in docs:
            result = await db.execute(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == doc.id)
                .order_by(DocumentChunk.chunk_index)
            )
            chunks = result.scalars().all()

            f.write(f"\n## {doc.filename}\n\n" if format == "md" else f"\n[{doc.filename}]\n\n")
            for c in chunks:
                f.write(f"{c.content}\n\n")

    media_type = "text/markdown" if format == "md" else "text/plain"
    return FileResponse(
        output_path,
        media_type=media_type,
        filename=f"{kb.name}.{format}",
    )
