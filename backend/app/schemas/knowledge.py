from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class ChunkStrategy(BaseModel):
    # 分块策略类型：recursive(递归字符,默认) / semantic(语义) / parent_child(父子)
    type: str = "recursive"
    chunk_size: int = 512
    chunk_overlap: int = 128
    separators: List[str] = ["\n\n", "\n", "。", "！", "？", "，", " ", ""]
    # ── parent_child 专用 ──
    parent_size: int = 1024          # 父块（最终返回给 LLM 的大块）尺寸
    child_size: int = 256            # 子块（用于精确检索的小块）尺寸
    child_overlap: int = 64          # 子块间重叠
    # ── semantic 专用 ──
    semantic_breakpoint_threshold: float = 0.3  # 相邻句余弦相似度低于此值即切分（越低越不易切）


class KnowledgeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    embedding_model: str = "bge-m3"
    chunk_strategy: Optional[ChunkStrategy] = None


class KnowledgeUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    chunk_strategy: Optional[ChunkStrategy] = None
    is_active: Optional[bool] = None


class KnowledgeResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    embedding_model: str
    chunk_strategy: Optional[dict] = None
    chroma_collection: str
    vector_dimension: int
    is_active: bool
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


# ── P2-9 KB 协作 / 权限 / 分享 ──
KB_ROLE_HIERARCHY = {"viewer": 1, "editor": 2, "admin": 3, "owner": 4}
KB_ROLES = ["viewer", "editor", "admin", "owner"]


class KBMemberAdd(BaseModel):
    user_id: str = Field(..., description="被邀请用户 ID")
    role: str = Field("viewer", description="角色: viewer|editor|admin|owner")


class KBMemberUpdate(BaseModel):
    role: str = Field(..., description="新角色: viewer|editor|admin|owner")


class KBMemberResponse(BaseModel):
    id: str
    kb_id: str
    user_id: str
    role: str
    username: Optional[str] = None
    display_name: Optional[str] = None
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


class KBShareCreate(BaseModel):
    permission: str = Field("view", description="权限: view|edit")
    expires_at: Optional[str] = Field(None, description="ISO 格式过期时间，可选")


class KBShareResponse(BaseModel):
    id: str
    kb_id: str
    token: str
    permission: str
    created_by: str
    created_at: str
    expires_at: Optional[str] = None

    class Config:
        from_attributes = True
