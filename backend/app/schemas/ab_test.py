"""A/B 测试框架请求/响应 Schema（Phase 5: 高级演进）"""
from typing import Optional, List
from pydantic import BaseModel, Field


# ========== 变体配置 ==========

class VariantConfig(BaseModel):
    model: str = "openai/deepseek-v3"
    temperature: float = 0.7
    prompt: Optional[str] = None
    strategy: str = "agent"  # agent | rag | naive | graph | multi_agent


class VariantCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    is_control: bool = False
    traffic_weight: int = Field(default=1, ge=1)
    config: VariantConfig


class VariantResponse(BaseModel):
    id: str
    experiment_id: str
    name: str
    description: Optional[str] = None
    is_control: bool
    traffic_weight: int
    config: VariantConfig
    created_at: str
    updated_at: str


# ========== 实验 ==========

class ExperimentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    kb_id: Optional[str] = None
    traffic_allocation: int = Field(default=100, ge=0, le=100)
    metric: str = "faithfulness"
    variants: List[VariantCreate] = Field(..., min_length=2)


class ExperimentUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    traffic_allocation: Optional[int] = Field(default=None, ge=0, le=100)
    metric: Optional[str] = None


class ExperimentResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    kb_id: Optional[str] = None
    status: str
    traffic_allocation: int
    metric: str
    variants: List[VariantResponse] = []
    created_at: str
    updated_at: str


# ========== 事件上报 ==========

class ABEventCreate(BaseModel):
    experiment_id: str
    variant_id: str
    event_type: str = "response"
    message_id: Optional[str] = None
    conversation_id: Optional[str] = None
    latency_ms: int = 0
    tokens_input: int = 0
    tokens_output: int = 0
    score: Optional[float] = None
    metadata: Optional[dict] = None


class ABEventResponse(BaseModel):
    id: str
    experiment_id: str
    variant_id: str
    event_type: str
    latency_ms: int
    tokens_input: int
    tokens_output: int
    score: Optional[float] = None
    created_at: str


# ========== 结果统计 ==========

class VariantStat(BaseModel):
    variant_id: str
    name: str
    is_control: bool
    assignments: int = 0
    responses: int = 0
    avg_latency_ms: float = 0.0
    avg_tokens_output: float = 0.0
    avg_score: Optional[float] = None
    feedback_positive: int = 0
    feedback_negative: int = 0


class ExperimentResult(BaseModel):
    experiment_id: str
    name: str
    status: str
    metric: str
    variants: List[VariantStat] = []
