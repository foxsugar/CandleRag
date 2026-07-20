"""文档上传与管理 API（Phase 3：支持图片上传）"""
import asyncio
import logging
import os
import tempfile
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_vector_store, require_user, require_superuser
from app.db.vector_store import VectorStoreManager
from app.db.models.document import Document, DocumentStatus
from app.db.models.user import User
from app.schemas.document import DocumentResponse, DocumentListResponse
from app.services.document_service import DocumentService
from app.services.knowledge_service import KnowledgeService
from app.core.rag.highlight import compute_highlights, compute_semantic_highlights
from app.core.security.audit import log_audit
from app.config.settings import settings
from app.tasks.celery_app import celery_app
from sqlalchemy import select

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_user)])

# Phase 3: 支持图片文件类型
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".txt", ".md", ".csv", ".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _dispatch_or_process(document_id: str) -> None:
    """派发文档处理任务。

    - CELERY_ENABLED=False 时直接同步处理；
    - CELERY_ENABLED=True 时优先用 Celery 异步处理，但会先探测是否有可用 worker，
      若 broker 不可达或没有任何 worker 在消费，则自动回退为同步处理，
      避免任务入队后无人消费而永远停在 pending。
    """
    from app.tasks.document_tasks import process_document

    if not settings.CELERY_ENABLED:
        logger.info(f"Celery 已禁用，同步处理文档: {document_id}")
        process_document(document_id)
        return

    try:
        inspector = celery_app.control.inspect(timeout=1.0)
        active = inspector.ping() or {}
        if active:
            process_document.delay(document_id)
            logger.info(f"已派发文档处理任务(Celery): {document_id}")
            return
        logger.warning("未检测到可用的 Celery worker，改为同步处理文档")
    except Exception as e:
        logger.warning(f"Celery 不可用 ({e})，改为同步处理文档")

    # 同步回退
    process_document(document_id)


def _doc_to_response(doc) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        kb_id=doc.kb_id,
        filename=doc.filename,
        file_type=doc.file_type,
        file_size=doc.file_size,
        status=doc.status.value if hasattr(doc.status, "value") else doc.status,
        error_message=doc.error_message,
        chunk_count=doc.chunk_count,
        page_count=doc.page_count,
        created_at=doc.created_at.isoformat() if doc.created_at else "",
        updated_at=doc.updated_at.isoformat() if doc.updated_at else "",
    )


@router.post("/knowledge/{kb_id}/documents", response_model=DocumentResponse, status_code=201)
async def upload_document(
    kb_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    current_user: User = Depends(require_user),
):
    """上传文档到知识库"""
    # 验证知识库存在
    kb_service = KnowledgeService(db, vector_store)
    kb = await kb_service.get_by_id(kb_id)
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")

    # 验证文件类型
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型: {ext}，支持: {', '.join(ALLOWED_EXTENSIONS)}",
        )

    # 保存文件到临时目录
    temp_dir = tempfile.mkdtemp(prefix="rag_upload_")
    temp_path = os.path.join(temp_dir, file.filename or "upload")
    content = await file.read()
    with open(temp_path, "wb") as f:
        f.write(content)

    file_type = ext.lstrip(".")
    file_size = len(content)

    # 创建文档记录
    doc_service = DocumentService(db, vector_store)
    doc = await doc_service.create_document(
        kb_id=kb_id,
        filename=file.filename or "unknown",
        file_type=file_type,
        file_size=file_size,
        file_path=temp_path,
    )

    # 触发文档处理（Celery 异步 / 同步回退）
    _dispatch_or_process(doc.id)

    # L3: 审计文档上传
    await log_audit(
        db, action="document.upload", user_id=current_user.id, kb_id=kb_id,
        target=doc.filename, detail=f"file_type={file_type} size={file_size}",
    )

    return _doc_to_response(doc)


@router.get("/knowledge/{kb_id}/documents", response_model=dict)
async def list_documents(
    kb_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """获取知识库下的文档列表"""
    doc_service = DocumentService(db, vector_store)
    items, total = await doc_service.get_documents_by_kb(kb_id, skip=skip, limit=limit)
    return {
        "items": [_doc_to_response(doc) for doc in items],
        "total": total,
    }


@router.get("/knowledge/{kb_id}/documents/{doc_id}", response_model=DocumentResponse)
async def get_document(
    kb_id: str,
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """获取文档详情"""
    doc_service = DocumentService(db, vector_store)
    doc = await doc_service.get_by_id(doc_id)
    if not doc or doc.kb_id != kb_id:
        raise HTTPException(status_code=404, detail="文档不存在")
    return _doc_to_response(doc)


@router.delete("/documents/{doc_id}")
async def delete_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    current_user: User = Depends(require_user),
):
    """删除文档（含 Chroma 向量）"""
    doc_service = DocumentService(db, vector_store)
    success = await doc_service.delete_document(doc_id)
    if not success:
        raise HTTPException(status_code=404, detail="文档不存在")
    # L3: 审计文档删除
    await log_audit(
        db, action="document.delete", user_id=current_user.id, target=doc_id,
    )
    return {"message": "文档已删除"}


@router.get("/documents/{doc_id}/file")
async def get_document_file(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """返回文档原始文件，供前端查看器深链预览（PDF 支持 #page=N 跳转）。"""
    doc_service = DocumentService(db, vector_store)
    doc = await doc_service.get_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    if not doc.file_path or not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="文件不存在或已被清理")
    media_type = "application/pdf" if (doc.file_type or "").lower() == "pdf" else None
    return FileResponse(
        doc.file_path,
        filename=doc.filename,
        media_type=media_type,
        content_disposition_type="inline",
    )


@router.get("/documents/{doc_id}/chunks/{chunk_id}")
async def get_chunk_full(
    doc_id: str,
    chunk_id: str,
    q: Optional[str] = Query(None, description="用户问题，用于计算高亮偏移"),
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """返回切片完整内容（查看器"加载完整片段"），可选 q 计算高亮。"""
    doc_service = DocumentService(db, vector_store)
    chunk = await doc_service.get_chunk_by_chroma_id(doc_id, chunk_id)
    if not chunk:
        raise HTTPException(status_code=404, detail="片段不存在")
    content = chunk.content or ""
    meta = chunk.meta_data or {}
    # 语义级高亮（bge-m3 句向量）；无 q 时不计算。优先用索引预存的句向量（零句子 embed）
    if q:
        highlights = await asyncio.to_thread(
            compute_semantic_highlights, content, q, None, chunk.sentence_embeddings
        )
    else:
        highlights = []
    return {
        "content": content,
        "highlights": highlights,
        "page": meta.get("page_index"),
        "document_id": doc_id,
        "chunk_id": chunk_id,
    }


# ========== L4: 可疑文档检测与响应（管理员） ==========

@router.get("/documents/flagged", response_model=dict)
async def list_flagged_documents(
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    _: User = Depends(require_superuser),
):
    """L4: 列出被标记为疑似注入/可疑的文档（管理员）"""
    result = await db.execute(select(Document).where(Document.is_flagged.is_(True)))
    docs = result.scalars().all()
    return {
        "items": [_doc_to_response(d) for d in docs],
        "total": len(docs),
    }


@router.post("/documents/{doc_id}/flag")
async def flag_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    current_user: User = Depends(require_superuser),
):
    """L4: 手动标记文档为可疑（下架其检索）"""
    doc_service = DocumentService(db, vector_store)
    doc = await doc_service.get_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    doc.is_flagged = True
    await db.commit()
    await log_audit(db, action="document.flag", user_id=current_user.id, target=doc_id)
    return {"message": "文档已标记为可疑，已下架检索", "doc_id": doc_id}


@router.post("/documents/{doc_id}/unflag")
async def unflag_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    current_user: User = Depends(require_superuser),
):
    """L4: 解除文档可疑标记（恢复检索）"""
    doc_service = DocumentService(db, vector_store)
    doc = await doc_service.get_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    doc.is_flagged = False
    await db.commit()
    await log_audit(db, action="document.unflag", user_id=current_user.id, target=doc_id)
    return {"message": "文档已解除可疑标记，恢复检索", "doc_id": doc_id}


@router.post("/documents/{doc_id}/reindex")
async def reindex_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    current_user: User = Depends(require_user),
):
    """重新索引文档"""
    doc_service = DocumentService(db, vector_store)
    doc = await doc_service.get_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    # 重新触发处理（Celery 异步 / 同步回退）
    _dispatch_or_process(doc_id)
    # L3: 审计文档重建索引
    await log_audit(
        db, action="document.reindex", user_id=current_user.id, kb_id=doc.kb_id,
        target=doc_id,
    )
    return {"message": "已重新触发文档处理"}
