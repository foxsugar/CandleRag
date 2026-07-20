"""知识库 CRUD API（含 P2-9 KB 协作 / 权限 / 分享）"""
import logging
import os
import tempfile
from datetime import datetime
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_vector_store, require_user, require_kb_role
from app.db.vector_store import VectorStoreManager
from app.db.models.user import User
from app.schemas.knowledge import (
    KnowledgeCreate,
    KnowledgeUpdate,
    KnowledgeResponse,
    KBMemberAdd,
    KBMemberUpdate,
    KBMemberResponse,
    KBShareCreate,
    KBShareResponse,
)
from app.services.knowledge_service import KnowledgeService
from app.services.kb_collaboration_service import KBCollaborationService
from app.services.document_service import DocumentService
from app.core.rag.url_ingest import fetch_url_text
from app.core.security.audit import log_audit
from app.config.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_user)])


def _kb_to_response(kb) -> KnowledgeResponse:
    """将 ORM 模型转为 Pydantic 响应"""
    return KnowledgeResponse(
        id=kb.id,
        name=kb.name,
        description=kb.description,
        embedding_model=kb.embedding_model,
        chunk_strategy=kb.chunk_strategy,
        chroma_collection=kb.chroma_collection,
        vector_dimension=kb.vector_dimension,
        is_active=kb.is_active,
        created_at=kb.created_at.isoformat() if kb.created_at else "",
        updated_at=kb.updated_at.isoformat() if kb.updated_at else "",
    )


@router.get("", response_model=dict)
async def list_knowledge_bases(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    user: User = Depends(require_user),
):
    """获取知识库列表（仅返回当前用户有权访问的库）"""
    service = KnowledgeService(db, vector_store)
    collab = KBCollaborationService(db)
    items, total = await service.get_list(skip=skip, limit=limit)
    accessible = []
    for kb in items:
        if await collab.has_access(
            kb.id, user.id, "viewer", superuser=user.is_superuser
        ):
            accessible.append(kb)
    return {
        "items": [_kb_to_response(kb) for kb in accessible],
        "total": len(accessible),
    }


@router.post("", response_model=KnowledgeResponse, status_code=201)
async def create_knowledge_base(
    data: KnowledgeCreate,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    user: User = Depends(require_user),
):
    """创建知识库（创建者自动成为 owner）"""
    service = KnowledgeService(db, vector_store)
    kb = await service.create(data)
    # P2-9: 创建者加入成员表并设为 owner
    collab = KBCollaborationService(db)
    await collab.add_member(kb.id, user.id, "owner")
    # L3: 审计知识库创建
    await log_audit(
        db, action="kb.create", user_id=user.id, kb_id=kb.id, target=kb.name,
    )
    return _kb_to_response(kb)


@router.get("/{kb_id}", response_model=KnowledgeResponse)
async def get_knowledge_base(
    kb_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    _: User = Depends(require_kb_role("viewer")),
):
    """获取知识库详情"""
    service = KnowledgeService(db, vector_store)
    kb = await service.get_by_id(kb_id)
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return _kb_to_response(kb)


@router.put("/{kb_id}", response_model=KnowledgeResponse)
async def update_knowledge_base(
    kb_id: str,
    data: KnowledgeUpdate,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    _: User = Depends(require_kb_role("editor")),
):
    """更新知识库（需 editor 及以上）"""
    service = KnowledgeService(db, vector_store)
    kb = await service.update(kb_id, data)
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return _kb_to_response(kb)


@router.delete("/{kb_id}")
async def delete_knowledge_base(
    kb_id: str,
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    current_user: User = Depends(require_user),
    _: User = Depends(require_kb_role("owner")),
):
    """删除知识库（含 Chroma 集合，需 owner）"""
    service = KnowledgeService(db, vector_store)
    success = await service.delete(kb_id)
    if not success:
        raise HTTPException(status_code=404, detail="知识库不存在")
    # L3: 审计知识库删除
    await log_audit(
        db, action="kb.delete", user_id=current_user.id, kb_id=kb_id,
    )
    return {"message": "知识库已删除"}


@router.post("/{kb_id}/ingest-url", status_code=201)
async def ingest_url(
    kb_id: str,
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
    _: User = Depends(require_kb_role("editor")),
):
    """P2-10: 从网页 URL 抓取正文并入库（复用文档处理流水线）。"""
    if not settings.URL_INGEST_ENABLED:
        raise HTTPException(status_code=403, detail="URL 摄取功能未启用")

    url = (payload or {}).get("url", "") or ""
    if not url or not url.lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="请提供合法的 URL（需以 http/https 开头）")

    kb_service = KnowledgeService(db, vector_store)
    kb = await kb_service.get_by_id(kb_id)
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")

    try:
        text = await fetch_url_text(url)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"网页抓取/解析失败：{e}")

    # 写入临时 .txt，复用文档解析→切片→嵌入流水线
    temp_dir = tempfile.mkdtemp(prefix="rag_url_")
    from urllib.parse import urlparse

    host = (urlparse(url).netloc or "web").replace(":", "_")
    temp_path = os.path.join(temp_dir, f"{host}.txt")
    with open(temp_path, "w", encoding="utf-8") as f:
        f.write(text)

    doc_service = DocumentService(db, vector_store)
    doc = await doc_service.create_document(
        kb_id=kb_id,
        filename=url,
        file_type="txt",
        file_size=len(text.encode("utf-8")),
        file_path=temp_path,
    )

    # 触发处理（Celery 异步 / 同步回退）
    from app.api.routes.document import _dispatch_or_process

    _dispatch_or_process(doc.id)

    return {
        "document_id": doc.id,
        "kb_id": kb_id,
        "filename": url,
        "file_type": "txt",
        "chars": len(text),
        "status": "processing",
    }


# ========== P2-9 KB 协作：成员管理 ==========

@router.get(
    "/{kb_id}/members",
    response_model=List[KBMemberResponse],
    dependencies=[Depends(require_kb_role("admin"))],
)
async def list_kb_members(
    kb_id: str,
    db: AsyncSession = Depends(get_db),
):
    """列出知识库成员（需 admin 及以上）"""
    collab = KBCollaborationService(db)
    rows = await collab.list_members(kb_id)
    return [
        KBMemberResponse(
            id=m.id,
            kb_id=m.kb_id,
            user_id=m.user_id,
            role=m.role,
            username=username,
            display_name=display_name,
            created_at=m.created_at.isoformat() if m.created_at else "",
            updated_at=m.updated_at.isoformat() if m.updated_at else "",
        )
        for m, username, display_name in rows
    ]


@router.post(
    "/{kb_id}/members",
    response_model=KBMemberResponse,
    status_code=201,
    dependencies=[Depends(require_kb_role("admin"))],
)
async def add_kb_member(
    kb_id: str,
    payload: KBMemberAdd,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """邀请成员（需 admin 及以上）"""
    collab = KBCollaborationService(db)
    try:
        m = await collab.add_member(kb_id, payload.user_id, payload.role)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    # L3: 审计成员添加
    await log_audit(
        db, action="kb.member.add", user_id=current_user.id, kb_id=kb_id,
        target=payload.user_id, detail=f"role={payload.role}",
    )
    return KBMemberResponse(
        id=m.id,
        kb_id=m.kb_id,
        user_id=m.user_id,
        role=m.role,
        created_at=m.created_at.isoformat() if m.created_at else "",
        updated_at=m.updated_at.isoformat() if m.updated_at else "",
    )


@router.put(
    "/{kb_id}/members/{user_id}",
    response_model=KBMemberResponse,
    dependencies=[Depends(require_kb_role("admin"))],
)
async def update_kb_member_role(
    kb_id: str,
    user_id: str,
    payload: KBMemberUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """修改成员角色（需 admin 及以上）"""
    collab = KBCollaborationService(db)
    try:
        ok = await collab.update_member_role(kb_id, user_id, payload.role)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not ok:
        raise HTTPException(status_code=404, detail="该用户不是知识库成员")
    # L3: 审计成员角色修改
    await log_audit(
        db, action="kb.member.update_role", user_id=current_user.id, kb_id=kb_id,
        target=user_id, detail=f"role={payload.role}",
    )
    # 返回更新后的真实成员记录
    rows = await collab.list_members(kb_id)
    for m, username, display_name in rows:
        if m.user_id == user_id:
            return KBMemberResponse(
                id=m.id,
                kb_id=m.kb_id,
                user_id=m.user_id,
                role=m.role,
                username=username,
                display_name=display_name,
                created_at=m.created_at.isoformat() if m.created_at else "",
                updated_at=m.updated_at.isoformat() if m.updated_at else "",
            )
    raise HTTPException(status_code=404, detail="该用户不是知识库成员")


@router.delete(
    "/{kb_id}/members/{user_id}",
    dependencies=[Depends(require_kb_role("admin"))],
)
async def remove_kb_member(
    kb_id: str,
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """移除成员（需 admin 及以上；不能移除 owner）"""
    collab = KBCollaborationService(db)
    try:
        ok = await collab.remove_member(kb_id, user_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not ok:
        raise HTTPException(status_code=404, detail="该用户不是知识库成员")
    # L3: 审计成员移除
    await log_audit(
        db, action="kb.member.remove", user_id=current_user.id, kb_id=kb_id,
        target=user_id,
    )
    return {"message": "已移除成员"}


# ========== P2-9 KB 协作：分享链接 ==========

@router.get(
    "/{kb_id}/shares",
    response_model=List[KBShareResponse],
    dependencies=[Depends(require_kb_role("admin"))],
)
async def list_kb_shares(
    kb_id: str,
    db: AsyncSession = Depends(get_db),
):
    """列出分享链接（需 admin 及以上）"""
    collab = KBCollaborationService(db)
    shares = await collab.list_shares(kb_id)
    return [
        KBShareResponse(
            id=s.id,
            kb_id=s.kb_id,
            token=s.token,
            permission=s.permission,
            created_by=s.created_by,
            created_at=s.created_at.isoformat() if s.created_at else "",
            expires_at=s.expires_at.isoformat() if s.expires_at else None,
        )
        for s in shares
    ]


@router.post(
    "/{kb_id}/shares",
    response_model=KBShareResponse,
    status_code=201,
    dependencies=[Depends(require_kb_role("admin"))],
)
async def create_kb_share(
    kb_id: str,
    payload: KBShareCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    """创建分享链接（需 admin 及以上）"""
    collab = KBCollaborationService(db)
    expires_at = None
    if payload.expires_at:
        try:
            expires_at = datetime.fromisoformat(payload.expires_at)
        except ValueError:
            raise HTTPException(status_code=400, detail="expires_at 格式错误（应为 ISO 时间）")
    try:
        s = await collab.create_share(
            kb_id, user.id, permission=payload.permission, expires_at=expires_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    # L3: 审计分享链接创建
    await log_audit(
        db, action="kb.share.create", user_id=user.id, kb_id=kb_id,
        target=s.token, detail=f"permission={payload.permission}",
    )
    return KBShareResponse(
        id=s.id,
        kb_id=s.kb_id,
        token=s.token,
        permission=s.permission,
        created_by=s.created_by,
        created_at=s.created_at.isoformat() if s.created_at else "",
        expires_at=s.expires_at.isoformat() if s.expires_at else None,
    )


@router.delete(
    "/{kb_id}/shares/{share_id}",
    dependencies=[Depends(require_kb_role("admin"))],
)
async def revoke_kb_share(
    kb_id: str,
    share_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """撤销分享链接（需 admin 及以上）"""
    collab = KBCollaborationService(db)
    ok = await collab.revoke_share(kb_id, share_id)
    if not ok:
        raise HTTPException(status_code=404, detail="分享链接不存在")
    # L3: 审计分享链接撤销
    await log_audit(
        db, action="kb.share.revoke", user_id=current_user.id, kb_id=kb_id,
        target=share_id,
    )
    return {"message": "已撤销分享链接"}
