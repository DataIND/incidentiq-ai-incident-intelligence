"""Investigations and everything the agents produce."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, Identity, Index, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import (
    ActionRisk,
    ActionStatus,
    ActionType,
    ApprovalDecision,
    EvidenceKind,
    HypothesisVerdict,
    InvestigationStatus,
    RootCauseCategory,
    StepStatus,
)
from app.models.base import Base, TimestampMixin, UUIDMixin, enum_type, fk, utcnow


class Investigation(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "investigations"
    __table_args__ = (
        # Two engineers clicking "investigate" together must not start two runs.
        Index(
            "uq_investigations_active_incident",
            "incident_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    incident_id: Mapped[uuid.UUID] = fk("incidents.id", ondelete="CASCADE")
    requested_by_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", index=False)
    status: Mapped[InvestigationStatus] = mapped_column(
        enum_type(InvestigationStatus), default=InvestigationStatus.QUEUED, index=True
    )
    attempts: Mapped[int] = mapped_column(default=0)
    summary: Mapped[str | None] = mapped_column(Text)
    report_markdown: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None]
    heartbeat_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]

    steps: Mapped[list["InvestigationStep"]] = relationship(
        order_by="InvestigationStep.id", lazy="raise"
    )
    evidence: Mapped[list["Evidence"]] = relationship(order_by="Evidence.id", lazy="raise")
    hypotheses: Mapped[list["Hypothesis"]] = relationship(order_by="Hypothesis.rank", lazy="raise")
    actions: Mapped[list["RemediationAction"]] = relationship(
        order_by="RemediationAction.position", lazy="raise"
    )


class InvestigationStep(Base):
    """Execution trace, written while the agent runs so progress is visible."""

    __tablename__ = "investigation_steps"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    investigation_id: Mapped[uuid.UUID] = fk("investigations.id", ondelete="CASCADE")
    node: Mapped[str] = mapped_column(String(64))
    tool: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[StepStatus] = mapped_column(enum_type(StepStatus))
    input: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    summary: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("investigation_id", "ref"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    investigation_id: Mapped[uuid.UUID] = fk("investigations.id", ondelete="CASCADE", index=False)
    ref: Mapped[str] = mapped_column(String(8))  # E1, E2, ... as cited by hypotheses
    kind: Mapped[EvidenceKind] = mapped_column(enum_type(EvidenceKind))
    source_id: Mapped[str | None] = mapped_column(String(128))
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)


class Hypothesis(UUIDMixin, Base):
    __tablename__ = "hypotheses"

    investigation_id: Mapped[uuid.UUID] = fk("investigations.id", ondelete="CASCADE")
    rank: Mapped[int]
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[RootCauseCategory] = mapped_column(enum_type(RootCauseCategory))
    confidence: Mapped[float]
    evidence_refs: Mapped[list[str]] = mapped_column(ARRAY(String(8)), default=list)
    verdict: Mapped[HypothesisVerdict] = mapped_column(
        enum_type(HypothesisVerdict), default=HypothesisVerdict.PROPOSED
    )


class RemediationAction(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "remediation_actions"

    investigation_id: Mapped[uuid.UUID] = fk("investigations.id", ondelete="CASCADE")
    incident_id: Mapped[uuid.UUID] = fk("incidents.id", ondelete="CASCADE")
    position: Mapped[int]
    action_type: Mapped[ActionType] = mapped_column(enum_type(ActionType))
    target_service: Mapped[str | None] = mapped_column(String(100))
    environment: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(300))
    rationale: Mapped[str] = mapped_column(Text)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    risk: Mapped[ActionRisk] = mapped_column(enum_type(ActionRisk))
    status: Mapped[ActionStatus] = mapped_column(enum_type(ActionStatus), index=True)
    expires_at: Mapped[datetime | None]
    executed_at: Mapped[datetime | None]
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    approval: Mapped["Approval | None"] = relationship(lazy="selectin", uselist=False)


class Approval(UUIDMixin, Base):
    """The human decision on an action. The unique key makes it final."""

    __tablename__ = "approvals"

    action_id: Mapped[uuid.UUID] = fk(
        "remediation_actions.id", ondelete="CASCADE", index=False, unique=True
    )
    decision: Mapped[ApprovalDecision] = mapped_column(enum_type(ApprovalDecision))
    decided_by_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", index=False)
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class LLMUsage(Base):
    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    task: Mapped[str] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(128))
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    # NULL when the model's price is unknown, so cost reports never show a false zero.
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    latency_ms: Mapped[int]
    investigation_id: Mapped[uuid.UUID | None] = fk("investigations.id", ondelete="SET NULL")
