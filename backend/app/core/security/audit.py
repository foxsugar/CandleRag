"""L3 操作审计：best-effort 写入审计日志。

在关键写操作（文档上传/删除、知识库增删、成员/分享变更）后调用，
失败仅告警，不影响主业务流程。
"""
import logging
from typing import Optional

logger = logging.getLogger(__name__)


async def log_audit(
    db,
    *,
    action: str,
    user_id: Optional[str] = None,
    kb_id: Optional[str] = None,
    target: Optional[str] = None,
    detail: Optional[str] = None,
    ip: Optional[str] = None,
) -> None:
    """记录一条审计日志（失败仅告警，不影响主流程）。"""
    try:
        from app.db.models.audit_log import AuditLog

        db.add(AuditLog(
            user_id=user_id,
            kb_id=kb_id,
            action=action,
            target=target,
            detail=detail,
            ip=ip,
        ))
        await db.commit()
    except Exception as e:
        logger.warning(f"审计日志写入失败（已忽略）: {e}")
