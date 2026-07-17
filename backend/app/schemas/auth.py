from pydantic import BaseModel, Field
from typing import Optional, List


# ── 注册 / 登录 ──

class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")
    email: str = Field(..., max_length=200)
    password: str = Field(..., min_length=6, max_length=128)
    display_name: Optional[str] = Field(None, max_length=100)


class UserLogin(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: "UserInfo"


class TokenRefresh(BaseModel):
    refresh_token: str


class UserInfo(BaseModel):
    id: str
    username: str
    email: str
    display_name: Optional[str] = None
    is_superuser: bool = False
    memory_enabled: bool = True

    model_config = {"from_attributes": True}


class UserUpdate(BaseModel):
    display_name: Optional[str] = None
    email: Optional[str] = None
    memory_enabled: Optional[bool] = None


class ChangePassword(BaseModel):
    old_password: str
    new_password: str = Field(..., min_length=6, max_length=128)


# ── 反馈 ──

class FeedbackCreate(BaseModel):
    message_id: str
    rating: int = Field(default=3, ge=1, le=5)
    category: Optional[str] = None
    comment: Optional[str] = None


class FeedbackResponse(BaseModel):
    id: str
    message_id: str
    rating: int
    category: Optional[str] = None
    comment: Optional[str] = None
    created_at: str


class FeedbackStats(BaseModel):
    total_feedback: int
    average_rating: float
    rating_distribution: dict
    category_distribution: dict


# ── 知识库标注 ──

class AnnotationCreate(BaseModel):
    kb_id: str
    question: str = Field(..., max_length=1000)
    expected_answer: Optional[str] = None


class AnnotationUpdate(BaseModel):
    actual_answer: Optional[str] = None
    retrieved_chunks: Optional[list] = None
    relevance_score: Optional[int] = Field(default=None, ge=1, le=5)
    is_approved: Optional[bool] = None
    notes: Optional[str] = None


class AnnotationResponse(BaseModel):
    id: str
    kb_id: str
    question: str
    expected_answer: Optional[str] = None
    actual_answer: Optional[str] = None
    retrieved_chunks: Optional[list] = None
    relevance_score: Optional[int] = None
    is_approved: Optional[bool] = None
    notes: Optional[str] = None
    created_at: str
    updated_at: str
