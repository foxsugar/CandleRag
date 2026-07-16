"""RAG 评测相关数据模型（Phase 5: ragas 评测）"""
from datetime import datetime
from typing import Optional
from enum import Enum

from sqlalchemy import String, Text, JSON, Float, Enum as SQLEnum, ForeignKey, Integer, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, SnowflakeMixin, TimestampMixin


class RunStatus(str, Enum):
    pending = "pending"
    running = "running"
    done = "done"
    failed = "failed"


class EvaluationDataset(Base, SnowflakeMixin, TimestampMixin):
    """评测测试集：一组问题 + 标准答案"""

    __tablename__ = "evaluation_datasets"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    kb_id: Mapped[Optional[str]] = mapped_column(
        String(20), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=True
    )
    case_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class EvaluationCase(Base, SnowflakeMixin, TimestampMixin):
    """测试集内的单条用例（问题 + 标准答案）"""

    __tablename__ = "evaluation_cases"

    dataset_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("evaluation_datasets.id", ondelete="CASCADE"), nullable=False
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    reference: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # 标准答案（ground truth）
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")  # manual | generated


class EvaluationRun(Base, SnowflakeMixin, TimestampMixin):
    """一次评测运行记录"""

    __tablename__ = "evaluation_runs"

    dataset_id: Mapped[Optional[str]] = mapped_column(
        String(20), ForeignKey("evaluation_datasets.id", ondelete="SET NULL"), nullable=True
    )
    kb_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="dataset")  # dataset | online
    params: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    status: Mapped[RunStatus] = mapped_column(SQLEnum(RunStatus), nullable=False, default=RunStatus.pending)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metrics_summary: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(3), nullable=True)


class EvaluationResult(Base, SnowflakeMixin, TimestampMixin):
    """评测运行中每条用例的逐条评分结果"""

    __tablename__ = "evaluation_results"

    run_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False
    )
    case_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # online 采样时为 None
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    contexts: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)  # 检索到的上下文文本列表
    reference: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    faithfulness: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    answer_relevancy: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    context_precision: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    context_recall: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    answer_correctness: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
