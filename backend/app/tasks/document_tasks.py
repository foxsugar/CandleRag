"""文档处理 Celery 任务：解析 → 切片 → 嵌入（Phase 3: 支持图片 OCR）"""
import asyncio
import logging
import os
from typing import List
from uuid import uuid4

from app.tasks.celery_app import celery_app

from app.db.session import async_session
from app.db.vector_store import get_vector_store
from app.db.models.document import Document, DocumentStatus
from app.db.models.document_chunk import DocumentChunk
from app.db.models.knowledge import KnowledgeBase
from app.config.settings import settings
from sqlalchemy import select

logger = logging.getLogger(__name__)

# ── 支持的文件类型（Phase 3 新增图片类型） ──────────────────────
TEXT_EXTENSIONS = {"txt", "md", "csv"}
PDF_EXTENSIONS = {"pdf"}
DOCX_EXTENSIONS = {"docx", "doc"}
IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "bmp"}

ALL_EXTENSIONS = TEXT_EXTENSIONS | PDF_EXTENSIONS | DOCX_EXTENSIONS | IMAGE_EXTENSIONS


def split_text_into_chunks(
    text: str,
    chunk_size: int = 512,
    chunk_overlap: int = 128,
    separators: List[str] = None,
) -> List[str]:
    """将文本按指定策略切片"""
    if separators is None:
        separators = ["\n\n", "\n", "。", "！", "？", "，", " ", ""]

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


def parse_document(file_path: str, file_type: str) -> str:
    """解析文档为纯文本（Phase 3: 支持图片 OCR）"""
    file_type = file_type.lower()

    # 纯文本格式
    if file_type in TEXT_EXTENSIONS:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    # PDF
    if file_type in PDF_EXTENSIONS:
        import pdfplumber
        with pdfplumber.open(file_path) as pdf:
            pages = [page.extract_text() or "" for page in pdf.pages]
        return "\n\n".join(pages)

    # DOCX / DOC
    if file_type in DOCX_EXTENSIONS:
        try:
            from unstructured.partition.docx import partition_docx
            elements = partition_docx(filename=file_path)
            return "\n\n".join([str(el) for el in elements])
        except Exception:
            from unstructured.partition.auto import partition
            elements = partition(filename=file_path, strategy="fast")
            return "\n\n".join([str(el) for el in elements])

    # ── Phase 3: 图片 OCR ──────────────────────────────────────
    if file_type in IMAGE_EXTENSIONS:
        return _ocr_image(file_path)

    # 其他格式（回退到 unstructured 通用解析）
    from unstructured.partition.auto import partition
    elements = partition(filename=file_path, strategy="fast")
    return "\n\n".join([str(el) for el in elements])


def _ocr_image(image_path: str) -> str:
    """使用 OCR 提取图片中的文字"""
    try:
        from app.core.rag.ocr_processor import get_ocr_processor
        ocr = get_ocr_processor()
        text = ocr.extract_text(image_path)

        # 添加图片元数据标记
        if text:
            return f"[图片OCR提取]: {image_path}\n\n{text}"
        else:
            return f"[图片OCR提取]: {image_path}（未识别到文字）"
    except Exception as e:
        logger.error(f"OCR failed for {image_path}: {e}")
        return f"[图片OCR提取失败]: {image_path}"


# ── 支持的格式描述 ──────────────────────────────────────────────

def get_supported_extensions_description() -> str:
    """获取支持的文件格式描述"""
    all_exts = sorted(ALL_EXTENSIONS)
    return ", ".join(all_exts)


# ── Celery 任务 ─────────────────────────────────────────────────

@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=5,
    name="process_document",
)
def process_document(self, document_id: str):
    """处理文档任务：解析 → 切片 → 嵌入 → 写入 Chroma"""
    import asyncio

    async def _process():
        async with async_session() as db:
            # 获取文档记录
            result = await db.execute(
                select(Document).where(Document.id == document_id)
            )
            doc = result.scalar_one_or_none()
            if not doc:
                logger.error(f"Document not found: {document_id}")
                return

            # 获取知识库信息
            kb_result = await db.execute(
                select(KnowledgeBase).where(KnowledgeBase.id == doc.kb_id)
            )
            kb = kb_result.scalar_one_or_none()
            if not kb:
                logger.error(f"Knowledge base not found: {doc.kb_id}")
                await _update_status(db, doc, DocumentStatus.failed, "知识库不存在")
                return

            try:
                await _update_status(db, doc, DocumentStatus.processing)

                # 1. 解析文档
                logger.info(f"Parsing document: {doc.filename}")
                file_path = doc.file_path
                if not file_path or not os.path.exists(file_path):
                    await _update_status(db, doc, DocumentStatus.failed, "文件路径不存在")
                    return

                # ── Phase 6: 复杂 PDF 混合解析路由 ──
                if doc.file_type.lower() in PDF_EXTENSIONS and settings.HYBRID_PDF_ENABLED:
                    from app.core.rag.pdf_hybrid_parser import parse_pdf_hybrid
                    import asyncio
                    hp = await asyncio.to_thread(parse_pdf_hybrid, file_path)
                    text = hp.markdown
                    doc.page_count = hp.page_count
                    doc.meta_data = {
                        **(doc.meta_data or {}),
                        "hybrid_parse": hp.stats,
                    }
                    logger.info(
                        f"混合解析 {doc.filename}: {hp.stats['rule_pages']}规则/"
                        f"{hp.stats['ocr_pages']}OCR/{hp.stats['vlm_pages']}VLM 页"
                    )
                else:
                    text = parse_document(file_path, doc.file_type)

                # 2. 切片
                chunk_strategy = kb.chunk_strategy or {}
                chunk_size = chunk_strategy.get("chunk_size", 512)
                chunk_overlap = chunk_strategy.get("chunk_overlap", 128)
                separators = chunk_strategy.get("separators", None)

                raw_chunks = split_text_into_chunks(text, chunk_size, chunk_overlap, separators)
                logger.info(f"Split into {len(raw_chunks)} chunks")

                # 3. 生成嵌入并写入 Chroma
                vector_store = get_vector_store()
                collection_name = kb.chroma_collection

                from langchain_ollama import OllamaEmbeddings
                emb_fn = OllamaEmbeddings(
                    model=settings.EMBEDDING_MODEL,
                    base_url=settings.OLLAMA_BASE_URL,
                )

                chroma_ids = []
                chunk_records = []
                all_embeddings = []
                all_documents = []
                all_metadatas = []

                for i, chunk_text in enumerate(raw_chunks):
                    chunk_id = str(uuid4())
                    chroma_ids.append(chunk_id)
                    chunk_records.append({
                        "content": chunk_text,
                        "chroma_id": chunk_id,
                        "metadata": {
                            "document_id": doc.id,
                            "kb_id": doc.kb_id,
                            "filename": doc.filename,
                            "chunk_index": i,
                            "file_type": doc.file_type,
                        },
                    })

                    try:
                        embedding_vec = emb_fn.embed_query(chunk_text)
                    except Exception as e:
                        logger.warning(f"Embedding failed for chunk {i}, using zeros: {e}")
                        embedding_vec = [0.0] * settings.EMBEDDING_DIMENSION

                    all_embeddings.append(embedding_vec)
                    all_documents.append(chunk_text)
                    all_metadatas.append(chunk_records[-1]["metadata"])

                # 批量写入 Chroma
                if chroma_ids:
                    vector_store.add_documents(
                        collection_name=collection_name,
                        ids=chroma_ids,
                        embeddings=all_embeddings,
                        documents=all_documents,
                        metadatas=all_metadatas,
                    )

                # 4. 保存切片到数据库
                for chunk in chunk_records:
                    db_chunk = DocumentChunk(
                        id=str(uuid4()),
                        document_id=doc.id,
                        kb_id=doc.kb_id,
                        chunk_index=chunk_records.index(chunk),
                        content=chunk["content"],
                        char_count=len(chunk["content"]),
                        chroma_id=chunk["chroma_id"],
                        meta_data=chunk["metadata"],
                    )
                    db.add(db_chunk)

                # 5. 更新文档状态
                doc.status = DocumentStatus.indexed
                doc.chunk_count = len(raw_chunks)
                await db.commit()
                logger.info(f"Document processed successfully: {doc.filename} ({len(raw_chunks)} chunks)")

            except Exception as e:
                await db.rollback()
                logger.error(f"Document processing failed: {e}")
                try:
                    await _update_status(db, doc, DocumentStatus.failed, str(e))
                except Exception:
                    pass
                raise self.retry(exc=e)

    async def _update_status(db, doc, status, error_msg=None):
        doc.status = status
        if error_msg:
            doc.error_message = error_msg
        await db.commit()

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_process())
    finally:
        loop.close()
