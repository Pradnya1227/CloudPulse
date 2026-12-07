import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class AlertThreshold(Base):
    """Configurable global (machine_id IS NULL) or per-machine resource alert thresholds."""

    __tablename__ = "alert_thresholds"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    machine_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("machines.id", ondelete="CASCADE"),
        nullable=True,
    )
    resource_type: Mapped[str] = mapped_column(String(16), nullable=False)
    warning_threshold: Mapped[float | None] = mapped_column(Float(precision=24), nullable=True)
    critical_threshold: Mapped[float] = mapped_column(Float(precision=24), nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        onupdate=func.now(),
    )

    machine = relationship("Machine", back_populates="thresholds")

    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('cpu', 'ram', 'disk')",
            name="ck_alert_thresholds_resource_type",
        ),
        CheckConstraint(
            "warning_threshold IS NULL OR (warning_threshold > 0 AND warning_threshold <= 100)",
            name="ck_alert_thresholds_warning_range",
        ),
        CheckConstraint(
            "critical_threshold > 0 AND critical_threshold <= 100",
            name="ck_alert_thresholds_critical_range",
        ),
        CheckConstraint(
            "warning_threshold IS NULL OR critical_threshold >= warning_threshold",
            name="ck_alert_thresholds_critical_gte_warning",
        ),
        Index(
            "uq_threshold_global_resource",
            "resource_type",
            unique=True,
            postgresql_where=text("machine_id IS NULL"),
            sqlite_where=text("machine_id IS NULL"),
        ),
        Index(
            "uq_threshold_machine_resource",
            "machine_id",
            "resource_type",
            unique=True,
            postgresql_where=text("machine_id IS NOT NULL"),
            sqlite_where=text("machine_id IS NOT NULL"),
        ),
    )
