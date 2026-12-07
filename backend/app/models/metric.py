import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Metric(Base):
    """Time-series host resource telemetry snapshot collected by the monitoring agent."""

    __tablename__ = "metrics"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    machine_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("machines.id", ondelete="CASCADE"),
        nullable=False,
    )
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    cpu_percent: Mapped[float] = mapped_column(Float(precision=24), nullable=False)
    ram_percent: Mapped[float] = mapped_column(Float(precision=24), nullable=False)
    ram_total_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ram_used_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ram_available_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)

    disk_percent: Mapped[float] = mapped_column(Float(precision=24), nullable=False)
    disk_total_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    disk_used_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    disk_available_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)

    network_bytes_sent: Mapped[int] = mapped_column(BigInteger, nullable=False)
    network_bytes_recv: Mapped[int] = mapped_column(BigInteger, nullable=False)

    machine = relationship("Machine", back_populates="metrics")

    __table_args__ = (
        CheckConstraint("cpu_percent >= 0 AND cpu_percent <= 100", name="ck_metrics_cpu_range"),
        CheckConstraint("ram_percent >= 0 AND ram_percent <= 100", name="ck_metrics_ram_range"),
        CheckConstraint("disk_percent >= 0 AND disk_percent <= 100", name="ck_metrics_disk_range"),
        CheckConstraint("ram_total_bytes >= 0", name="ck_metrics_ram_total_nonneg"),
        CheckConstraint("ram_used_bytes >= 0", name="ck_metrics_ram_used_nonneg"),
        CheckConstraint("ram_available_bytes >= 0", name="ck_metrics_ram_available_nonneg"),
        CheckConstraint("disk_total_bytes >= 0", name="ck_metrics_disk_total_nonneg"),
        CheckConstraint("disk_used_bytes >= 0", name="ck_metrics_disk_used_nonneg"),
        CheckConstraint("disk_available_bytes >= 0", name="ck_metrics_disk_available_nonneg"),
        CheckConstraint("network_bytes_sent >= 0", name="ck_metrics_net_sent_nonneg"),
        CheckConstraint("network_bytes_recv >= 0", name="ck_metrics_net_recv_nonneg"),
        Index("ix_metrics_machine_recorded_at", "machine_id", recorded_at.desc()),
        Index("ix_metrics_recorded_at", recorded_at.desc()),
    )
