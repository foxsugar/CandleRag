"""A/B 测试框架数据模型（Phase 5: 高级演进）

提供实验（Experiment）、变体（Variant）、分配（Assignment）与事件（Event）四张表，
用于对比不同模型 / prompt / 检索策略对回答质量与延迟的影响。
"""
from datetime import datetime
from typing import Optional
from enum import Enum

from sqlalchemy import (
    String, Text, JSON, Boolean, Float, Integer, DateTime,
    ForeignKey, Enum as SQLEnum,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, SnowflakeMixin, TimestampMixin


class ExperimentStatus(str, Enum):
    draft = "draft"
    active = "active"
    paused = "paused"
    completed = "completed"


class ABExperiment(Base, SnowflakeMixin, TimestampMixin):
    """A/B 实验：一组待对比的变体"""

    __tablename__ = "ab_experiments"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 关联的知识库（可选：仅对该知识库的流量做实验）
    kb_id: Mapped[Optional[str]] = mapped_column(
        String(20), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=True
    )
    status: Mapped[ExperimentStatus] = mapped_column(
        SQLEnum(ExperimentStatus), nullable=False, default=ExperimentStatus.draft
    )
    # 流量分配比例（0-100）：仅该百分比的流量进入实验，其余走默认
    traffic_allocation: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    # 实验目标指标（用于前端展示）：faithfulness / latency / tokens / feedback
    metric: Mapped[str] = mapped_column(String(50), nullable=False, default="faithfulness")


class ABVariant(Base, SnowflakeMixin, TimestampMixin):
    """实验变体：一个具体的配置（模型 / 温度 / prompt / 策略）"""

    __tablename__ = "ab_variants"

    experiment_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("ab_experiments.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_control: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 流量权重（相对值，总和不必为 100，按权重占比分配）
    traffic_weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # 变体配置：{"model": "...", "temperature": 0.7, "prompt": "...", "strategy": "agent"}
    config: Mapped[dict] = mapped_column(JSON, nullable=False)


class ABAssignment(Base, SnowflakeMixin, TimestampMixin):
    """用户/会话到变体的分配记录（保证同一用户稳定命中同一变体）"""

    __tablename__ = "ab_assignments"

    experiment_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("ab_experiments.id", ondelete="CASCADE"), nullable=False
    )
    variant_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("ab_variants.id", ondelete="CASCADE"), nullable=False
    )
    # 稳定分配的键（如 user_id 或匿名 session 指纹）
    bucket_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)


class ABEvent(Base, SnowflakeMixin, TimestampMixin):
    """实验事件：每次回答产生的指标样本（用于结果统计）"""

    __tablename__ = "ab_events"

    experiment_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("ab_experiments.id", ondelete="CASCADE"), nullable=False
    )
    variant_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("ab_variants.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False, default="response")
    message_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    conversation_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_input: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_output: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 质量评分（0-5，来自 Critic 或用户反馈，可选）
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    event_metadata: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
