"""RAG 评测相关 Pydantic Schema（Phase 5）"""
from typing import Optional, List
from pydantic import BaseModel, Field


# ── 测试集 ──
class EvaluationCaseCreate(BaseModel):
    question: str = Field(..., min_length=1)
    reference: Optional[str] = None  # 标准答案（ground truth）


class EvaluationDatasetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    kb_id: Optional[str] = None


class EvaluationCaseResponse(BaseModel):
    id: str
    dataset_id: str
    question: str
    reference: Optional[str] = None
    source: str
    created_at: str


class EvaluationDatasetResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    kb_id: Optional[str] = None
    case_count: int
    created_at: str


class EvaluationDatasetDetail(EvaluationDatasetResponse):
    cases: List[EvaluationCaseResponse] = []


class GenerateCasesRequest(BaseModel):
    """从知识库文档自动出题"""
    num_cases: int = Field(default=10, ge=1, le=100)
    sample: int = Field(default=30, ge=1, le=200)  # 从知识库随机抽取的 chunk 数量


# ── 评测运行 ──
class RunEvaluationRequest(BaseModel):
    kb_id: Optional[str] = None
    dataset_id: Optional[str] = None
    model: Optional[str] = None  # 留空则用 DEFAULT_MODEL
    source: str = "dataset"  # dataset | online
    sample_size: int = Field(default=20, ge=1, le=200)  # online 采样条数
    temperature: float = Field(default=0.0, ge=0, le=2.0)
    k: int = Field(default=10, ge=1, le=30)  # 检索 top-k


class EvaluationResultResponse(BaseModel):
    id: str
    case_id: Optional[str] = None
    question: str
    answer: Optional[str] = None
    contexts: Optional[list] = None
    reference: Optional[str] = None
    faithfulness: Optional[float] = None
    answer_relevancy: Optional[float] = None
    context_precision: Optional[float] = None
    context_recall: Optional[float] = None
    answer_correctness: Optional[float] = None
    error: Optional[str] = None


class EvaluationRunResponse(BaseModel):
    id: str
    dataset_id: Optional[str] = None
    kb_id: Optional[str] = None
    model: str
    source: str
    status: str
    error_message: Optional[str] = None
    metrics_summary: Optional[dict] = None
    sample_size: int
    created_at: str
    finished_at: Optional[str] = None
    results: List[EvaluationResultResponse] = []
