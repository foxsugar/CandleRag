"""P2-9 KB 协作：成员管理 + 分享链接 + 权限检查

角色层级（数值越大权限越高）：
    viewer(1) < editor(2) < admin(3) < owner(4)

向后兼容：若某知识库在 kb_members 中没有任何成员记录，视为 legacy 公开库，
所有已登录用户至少拥有 viewer 权限（保持升级前的全局共享行为）。
"""
import logging
import secrets
from datetime import datetime
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.snowflake import next_id_str
from app.db.models.kb_member import KBMember
from app.db.models.kb_share import KBShare
from app.db.models.user import User

logger = logging.getLogger(__name__)

KB_ROLE_HIERARCHY = {"viewer": 1, "editor": 2, "admin": 3, "owner": 4}
VALID_ROLES = set(KB_ROLE_HIERARCHY.keys())


def _role_ge(role: Optional[str], min_role: str) -> bool:
    if not role:
        return False
    return KB_ROLE_HIERARCHY.get(role, 0) >= KB_ROLE_HIERARCHY.get(min_role, 0)


class KBCollaborationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ───────── 成员 ─────────
    async def get_role(self, kb_id: str, user_id: str) -> Optional[str]:
        res = await self.db.execute(
            select(KBMember.role).where(
                KBMember.kb_id == kb_id, KBMember.user_id == user_id
            )
        )
        row = res.first()
        return row[0] if row else None

    async def member_count(self, kb_id: str) -> int:
        res = await self.db.execute(
            select(func.count(KBMember.id)).where(KBMember.kb_id == kb_id)
        )
        return res.scalar() or 0

    async def add_member(
        self, kb_id: str, user_id: str, role: str = "viewer"
    ) -> KBMember:
        if role not in VALID_ROLES:
            raise ValueError(f"无效角色: {role}")
        res = await self.db.execute(
            select(KBMember).where(
                KBMember.kb_id == kb_id, KBMember.user_id == user_id
            )
        )
        m = res.scalar_one_or_none()
        if m:
            m.role = role  # 已存在则更新角色
        else:
            m = KBMember(id=next_id_str(), kb_id=kb_id, user_id=user_id, role=role)
            self.db.add(m)
        await self.db.commit()
        await self.db.refresh(m)
        return m

    async def list_members(self, kb_id: str) -> list:
        res = await self.db.execute(
            select(KBMember, User.username, User.display_name)
            .join(User, User.id == KBMember.user_id, isouter=True)
            .where(KBMember.kb_id == kb_id)
            .order_by(KBMember.role)
        )
        return res.all()

    async def update_member_role(self, kb_id: str, user_id: str, role: str) -> bool:
        if role not in VALID_ROLES:
            raise ValueError(f"无效角色: {role}")
        res = await self.db.execute(
            select(KBMember).where(
                KBMember.kb_id == kb_id, KBMember.user_id == user_id
            )
        )
        m = res.scalar_one_or_none()
        if not m:
            return False
        m.role = role
        await self.db.commit()
        return True

    async def remove_member(self, kb_id: str, user_id: str) -> bool:
        res = await self.db.execute(
            select(KBMember).where(
                KBMember.kb_id == kb_id, KBMember.user_id == user_id
            )
        )
        m = res.scalar_one_or_none()
        if not m:
            return False
        if m.role == "owner":
            raise ValueError("不能移除知识库拥有者，请先将其所有权转移给他人")
        await self.db.delete(m)
        await self.db.commit()
        return True

    async def get_accessible_kb_ids(self, user_id: str) -> set:
        res = await self.db.execute(
            select(KBMember.kb_id).where(KBMember.user_id == user_id)
        )
        return {r[0] for r in res.all()}

    # ───────── 分享 ─────────
    async def create_share(
        self,
        kb_id: str,
        created_by: str,
        permission: str = "view",
        expires_at: Optional[datetime] = None,
    ) -> KBShare:
        if permission not in ("view", "edit"):
            raise ValueError(f"无效分享权限: {permission}")
        token = secrets.token_urlsafe(24)
        s = KBShare(
            id=next_id_str(),
            kb_id=kb_id,
            token=token,
            permission=permission,
            created_by=created_by,
            expires_at=expires_at,
        )
        self.db.add(s)
        await self.db.commit()
        await self.db.refresh(s)
        return s

    async def list_shares(self, kb_id: str) -> list:
        res = await self.db.execute(
            select(KBShare)
            .where(KBShare.kb_id == kb_id)
            .order_by(KBShare.created_at.desc())
        )
        return list(res.scalars().all())

    async def revoke_share(self, kb_id: str, share_id: str) -> bool:
        res = await self.db.execute(
            select(KBShare).where(KBShare.id == share_id, KBShare.kb_id == kb_id)
        )
        s = res.scalar_one_or_none()
        if not s:
            return False
        await self.db.delete(s)
        await self.db.commit()
        return True

    async def resolve_token(self, token: str) -> Optional[KBShare]:
        if not token:
            return None
        res = await self.db.execute(select(KBShare).where(KBShare.token == token))
        s = res.scalar_one_or_none()
        if not s:
            return None
        if s.expires_at and s.expires_at < datetime.now():
            return None
        return s

    # ───────── 权限检查核心 ─────────
    async def has_access(
        self,
        kb_id: str,
        user_id: Optional[str],
        min_role: str = "viewer",
        share_token: Optional[str] = None,
        superuser: bool = False,
    ) -> bool:
        if superuser:
            return True
        # legacy 兼容：无任何成员记录的库视为公开，登录用户可读
        cnt = await self.member_count(kb_id)
        if cnt == 0:
            return user_id is not None
        if user_id:
            role = await self.get_role(kb_id, user_id)
            if _role_ge(role, min_role):
                return True
        if share_token:
            share = await self.resolve_token(share_token)
            if share and share.kb_id == kb_id:
                tok_role = "editor" if share.permission == "edit" else "viewer"
                if _role_ge(tok_role, min_role):
                    return True
        return False
