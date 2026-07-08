"""文档上传与管理 API（Phase 3：支持图片上传）"""
import logging
import os
import tempfile
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_vector_store
from app.db.vector_store import VectorStoreManager
from app.db.models.document import DocumentStatus
from app.schemas.document import DocumentResponse, DocumentListResponse
from app.services.document_service import DocumentService
from app.services.knowledge_service import KnowledgeService

logger = logging.getLogger(__name__)

router = APIRouter()

# Phase 3: 支持图片文件类型
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".txt", ".md", ".csv", ".png", ".jpg", ".jpeg", ".webp", ".bmp"}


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

    # 异步触发文档处理（Celery 任务）
    try:
        from app.tasks.document_tasks import process_document
        process_document.delay(doc.id)
        logger.info(f"Dispatched document processing task: {doc.id}")
    except Exception as e:
        logger.warning(f"Failed to dispatch Celery task: {e}")
        # 如果 Celery 不可用，同步处理
        try:
            from app.tasks.document_tasks import process_document as sync_process
            sync_process(doc.id)
        except Exception as processing_error:
            logger.error(f"Sync document processing failed: {processing_error}")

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
):
    """删除文档（含 Chroma 向量）"""
    doc_service = DocumentService(db, vector_store)
    success = await doc_service.delete_document(doc_id)
    if not success:
        raise HTTPException(status_code=404, detail="文档不存在")
    return {"message": "文档已删除"}


@router.post("/documents/{doc_id}/reindex")
async def reindex_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """重新索引文档"""
    doc_service = DocumentService(db, vector_store)
    doc = await doc_service.get_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    # 重新触发处理
    try:
        from app.tasks.document_tasks import process_document
        process_document.delay(doc_id)
        logger.info(f"Dispatched reindex task: {doc_id}")
    except Exception as e:
        logger.warning(f"Failed to dispatch Celery task for reindex: {e}")
        # Celery 不可用时，同步处理（开发环境回退）
        try:
            from app.tasks.document_tasks import process_document as sync_process
            sync_process(doc_id)
        except Exception as processing_error:
            logger.error(f"Sync document processing failed: {processing_error}")
            raise HTTPException(status_code=500, detail=f"触发重新处理失败: {processing_error}")
    return {"message": "已重新触发文档处理"}
