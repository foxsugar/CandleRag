"""文档处理 Celery 任务：解析 → 切片 → 嵌入（Phase 3: 支持图片 OCR）"""
import asyncio
import logging
import os
from dataclasses import dataclass
from typing import List, Optional
from uuid import uuid4

from app.tasks.celery_app import celery_app

from app.db.session import async_session
from app.db.vector_store import get_vector_store
from app.db.models.document import Document, DocumentStatus
from app.core.snowflake import next_id_str
from app.db.models.document_chunk import DocumentChunk
from app.db.models.knowledge import KnowledgeBase
from app.config.settings import settings
from app.core.security.injection_scan import scan_text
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


@dataclass
class _ChunkPayload:
    """待写入单元：文本 + 溯源 + 父子关系。

    - is_parent=True : 父块，最终返回给 LLM 的内容，写入 Chroma 与数据库
    - is_parent=False: 子块（仅 parent_child 策略），用于精确检索，仅写入 Chroma
    """
    chroma_id: str
    content: str
    is_parent: bool = False
    parent_id: Optional[str] = None
    metadata: dict = None          # 额外 metadata（chunk_type / parent_id 等）
    page_index: Optional[int] = None
    source_level: Optional[str] = None
    sentence_embeddings: Optional[list] = None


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

                # 切片策略
                chunk_strategy = kb.chunk_strategy or {}
                stype = chunk_strategy.get("type", "recursive")
                chunk_size = chunk_strategy.get("chunk_size", 512)
                chunk_overlap = chunk_strategy.get("chunk_overlap", 128)
                separators = chunk_strategy.get("separators", None)

                # 1. 解析文档（PDF 混合解析路由 / 普通解析），得到 pages
                if doc.file_type.lower() in PDF_EXTENSIONS and settings.HYBRID_PDF_ENABLED:
                    from app.core.rag.pdf_hybrid_parser import parse_pdf_hybrid
                    hp = await asyncio.to_thread(parse_pdf_hybrid, file_path)
                    doc.page_count = hp.page_count
                    doc.meta_data = {**(doc.meta_data or {}), "hybrid_parse": hp.stats}
                    if hp.stats.get("rule_backend") == "mineru":
                        pages = [
                            (p.markdown, p.page_index, "rule")
                            for p in hp.pages if p.markdown.strip()
                        ] or [(hp.markdown, None, "rule")]
                    else:
                        pages = [(p.markdown, p.page_index, p.level.value) for p in hp.pages]
                    logger.info(
                        f"混合解析 {doc.filename}: {hp.stats['rule_pages']}规则/"
                        f"{hp.stats['ocr_pages']}OCR/{hp.stats['vlm_pages']}VLM 页"
                    )
                else:
                    text = parse_document(file_path, doc.file_type)
                    pages = [(text, None, "unknown")]

                # 2. 分块（按策略产出 _ChunkPayload 列表）
                from app.core.rag.chunking import (
                    split_text_recursive, split_text_semantic, split_parent_child,
                )
                from app.core.rag.embeddings import embed_documents as _embed_documents

                payloads: List[_ChunkPayload] = []
                for md, page_index, level in pages:
                    if not md or not md.strip():
                        continue
                    if stype == "parent_child":
                        pc = split_parent_child(
                            md,
                            chunk_strategy.get("parent_size", 1024),
                            chunk_strategy.get("child_size", 256),
                            chunk_strategy.get("child_overlap", 64),
                            separators,
                        )
                        for p_text, children in pc:
                            pid = str(uuid4())
                            payloads.append(_ChunkPayload(
                                chroma_id=pid, content=p_text, is_parent=True,
                                metadata={"chunk_type": "parent"},
                                page_index=page_index, source_level=level,
                            ))
                            for c_text in children:
                                cid = str(uuid4())
                                payloads.append(_ChunkPayload(
                                    chroma_id=cid, content=c_text, is_parent=False,
                                    parent_id=pid,
                                    metadata={"chunk_type": "child", "parent_id": pid},
                                    page_index=page_index, source_level=level,
                                ))
                    elif stype == "semantic":
                        for c in split_text_semantic(
                            md, chunk_size, chunk_overlap, separators,
                            _embed_documents,
                            chunk_strategy.get("semantic_breakpoint_threshold", 0.3),
                        ):
                            payloads.append(_ChunkPayload(
                                chroma_id=str(uuid4()), content=c, is_parent=False,
                                metadata={}, page_index=page_index, source_level=level,
                            ))
                    else:  # recursive（默认）
                        for c in split_text_recursive(md, chunk_size, chunk_overlap, separators):
                            payloads.append(_ChunkPayload(
                                chroma_id=str(uuid4()), content=c, is_parent=False,
                                metadata={}, page_index=page_index, source_level=level,
                            ))

                logger.info(f"Split into {len(payloads)} payloads (strategy={stype})")

                # L2/L4: 文档文本注入扫描（标记可疑分片，为 L4 可疑文档下架铺垫）
                if settings.INJECTION_SCAN_ENABLED:
                    _suspicious = sum(1 for _p in payloads if scan_text(_p.content)["hit"])
                    if _suspicious:
                        doc.is_flagged = True
                        logger.warning(
                            f"[注入扫描] 文档 {doc.filename} 含 {_suspicious} 个疑似注入分片，已标记 is_flagged"
                        )

                # 3. 生成嵌入并写入 Chroma
                vector_store = get_vector_store()
                collection_name = kb.chroma_collection

                from app.core.rag.embeddings import embed_documents
                from app.core.rag.highlight import _split_sentences_with_spans

                # 持久化到 DB 的 payload：normal/semantic 全部；parent_child 仅 parent
                db_payloads = [p for p in payloads if stype != "parent_child" or p.is_parent]

                # ── 语义高亮预计算（方案 B）：对"最终内容"(db_payloads) 切句 + embed ──
                # 查询高亮时只 embed query 一次 + 内存余弦，零句子 Ollama 调用。
                _flat_sents: list = []
                _payload_spans: list = []
                for _p in db_payloads:
                    _spans = _split_sentences_with_spans(_p.content)
                    _payload_spans.append(_spans)
                    _flat_sents.extend(s for _, _, s in _spans)

                _sent_vecs = None
                if _flat_sents:
                    try:
                        _sent_vecs = embed_documents(_flat_sents)  # 文档编码，无前缀
                    except Exception as _e:
                        logger.warning(f"Sentence embedding precompute failed, skip: {_e}")
                        _sent_vecs = None
                if _sent_vecs is not None:
                    _vi = 0
                    for _p, _spans in zip(db_payloads, _payload_spans):
                        _sents_data = []
                        for _s, _e, _sent in _spans:
                            _vec = _sent_vecs[_vi] if _vi < len(_sent_vecs) else None
                            _vi += 1
                            if _vec is not None:
                                _sents_data.append([_s, _e, _vec])
                        _p.sentence_embeddings = _sents_data

                # 构造全部 payload（parent + child）的 Chroma 写入数据
                base_meta = {
                    "document_id": doc.id,
                    "kb_id": doc.kb_id,
                    "filename": doc.filename,
                    "file_type": doc.file_type,
                }
                all_contents = [_p.content for _p in payloads]
                all_ids = [_p.chroma_id for _p in payloads]
                all_metadatas = []
                for idx, _p in enumerate(payloads):
                    m = {**base_meta, "chunk_index": idx}
                    m.update(_p.metadata or {})
                    m["page_index"] = _p.page_index if _p.page_index is not None else -1
                    m["source_level"] = _p.source_level or "unknown"
                    all_metadatas.append(m)

                # 批量生成嵌入（文档不加 bge-m3 前缀，符合最佳实践）；失败逐条兜底
                try:
                    all_embeddings = embed_documents(all_contents)
                except Exception as e:
                    logger.warning(f"Batch embedding failed, fallback per-chunk: {e}")
                    all_embeddings = []
                    for _t in all_contents:
                        try:
                            all_embeddings.append(embed_documents([_t])[0])
                        except Exception as _e2:
                            logger.warning(f"Embedding failed for a chunk, using zeros: {_e2}")
                            all_embeddings.append([0.0] * settings.EMBEDDING_DIMENSION)

                # 批量写入 Chroma（parent + child 全部）
                if all_ids:
                    vector_store.add_documents(
                        collection_name=collection_name,
                        ids=all_ids,
                        embeddings=all_embeddings,
                        documents=all_contents,
                        metadatas=all_metadatas,
                    )

                # 4. 保存持久化切片到数据库（跳过 parent_child 的 child）
                db_idx = 0
                for _p, _meta in zip(payloads, all_metadatas):
                    if stype == "parent_child" and not _p.is_parent:
                        continue
                    db_chunk = DocumentChunk(
                        id=next_id_str(),
                        document_id=doc.id,
                        kb_id=doc.kb_id,
                        chunk_index=db_idx,
                        content=_p.content,
                        char_count=len(_p.content),
                        chroma_id=_p.chroma_id,
                        meta_data=_meta,
                        sentence_embeddings=_p.sentence_embeddings,
                    )
                    db.add(db_chunk)
                    db_idx += 1

                # 5. 更新文档状态
                doc.status = DocumentStatus.indexed
                doc.chunk_count = db_idx
                doc.error_message = None
                await db.commit()
                logger.info(
                    f"Document processed successfully: {doc.filename} "
                    f"({db_idx} chunks persisted, {len(payloads)} total, strategy={stype})"
                )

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
