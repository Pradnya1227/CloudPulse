import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import APIError
from app.models.machine import Machine
from app.models.metric import Metric
from app.schemas.metric import (
    AggregationType,
    HistoryRange,
    HistoryResource,
    MetricHistoryPoint,
    MetricHistoryResponse,
    MetricHistorySummary,
)

RANGE_CONFIG: dict[HistoryRange, tuple[timedelta, AggregationType, int | None]] = {
    "15m": (timedelta(minutes=15), "raw", None),
    "1h": (timedelta(hours=1), "raw", None),
    "24h": (timedelta(hours=24), "bucket_5m", 300),
    "7d": (timedelta(days=7), "bucket_1h", 3600),
}


def _round_opt(value: float | None) -> float | None:
    if value is None:
        return None
    return round(float(value), 2)


def _normalize_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _filter_point_fields(
    point: MetricHistoryPoint,
    resource: HistoryResource,
) -> MetricHistoryPoint:
    if resource == "all":
        return point
    return MetricHistoryPoint(
        timestamp=point.timestamp,
        cpu_percent=point.cpu_percent if resource == "cpu" else None,
        ram_percent=point.ram_percent if resource == "ram" else None,
        disk_percent=point.disk_percent if resource == "disk" else None,
        network_bytes_sent=point.network_bytes_sent if resource == "network" else None,
        network_bytes_recv=point.network_bytes_recv if resource == "network" else None,
        sample_count=point.sample_count,
    )


def get_machine_metric_history(
    db: Session,
    machine_id: uuid.UUID,
    time_range: HistoryRange,
    resource: HistoryResource = "all",
    limit: int = 500,
    now: datetime | None = None,
) -> MetricHistoryResponse:
    """Query historical metrics and compute summary statistics for a machine."""
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Machine not found.",
            error_code="MACHINE_NOT_FOUND",
        )

    window_end = _normalize_utc(now) if now is not None else datetime.now(UTC)
    delta, aggregation, interval_seconds = RANGE_CONFIG[time_range]
    window_start = window_end - delta

    summary_row = db.execute(
        select(
            func.count(Metric.id),
            func.avg(Metric.cpu_percent),
            func.avg(Metric.ram_percent),
            func.avg(Metric.disk_percent),
            func.max(Metric.cpu_percent),
            func.max(Metric.ram_percent),
            func.max(Metric.disk_percent),
        ).where(
            Metric.machine_id == machine_id,
            Metric.recorded_at >= window_start,
            Metric.recorded_at <= window_end,
        )
    ).one()

    sample_count = int(summary_row[0] or 0)
    summary = MetricHistorySummary(
        sample_count=sample_count,
        avg_cpu_percent=_round_opt(summary_row[1]),
        avg_ram_percent=_round_opt(summary_row[2]),
        avg_disk_percent=_round_opt(summary_row[3]),
        max_cpu_percent=_round_opt(summary_row[4]),
        max_ram_percent=_round_opt(summary_row[5]),
        max_disk_percent=_round_opt(summary_row[6]),
    )

    if sample_count == 0:
        return MetricHistoryResponse(
            machine_id=machine_id,
            range=time_range,
            resource=resource,
            aggregation=aggregation,
            aggregation_interval_seconds=interval_seconds,
            window_start=window_start,
            window_end=window_end,
            limit=limit,
            truncated=False,
            summary=summary,
            points=[],
        )

    if aggregation == "raw":
        rows = list(
            db.scalars(
                select(Metric)
                .where(
                    Metric.machine_id == machine_id,
                    Metric.recorded_at >= window_start,
                    Metric.recorded_at <= window_end,
                )
                .order_by(Metric.recorded_at.desc())
                .limit(limit + 1)
            ).all()
        )
        truncated = len(rows) > limit
        bounded_rows = rows[:limit]
        bounded_rows.reverse()

        points = [
            _filter_point_fields(
                MetricHistoryPoint(
                    timestamp=_normalize_utc(row.recorded_at),
                    cpu_percent=round(float(row.cpu_percent), 2),
                    ram_percent=round(float(row.ram_percent), 2),
                    disk_percent=round(float(row.disk_percent), 2),
                    network_bytes_sent=int(row.network_bytes_sent),
                    network_bytes_recv=int(row.network_bytes_recv),
                    sample_count=1,
                ),
                resource,
            )
            for row in bounded_rows
        ]
    else:
        assert interval_seconds is not None
        dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"

        if dialect_name == "postgresql":
            if interval_seconds == 3600:
                bucket_expr = func.date_trunc("hour", Metric.recorded_at)
            else:
                bucket_expr = func.to_timestamp(
                    func.floor(func.extract("epoch", Metric.recorded_at) / interval_seconds)
                    * interval_seconds
                )
        else:
            epoch_expr = cast(func.strftime("%s", Metric.recorded_at), Integer)
            bucket_expr = (epoch_expr // interval_seconds) * interval_seconds

        agg_rows = db.execute(
            select(
                bucket_expr.label("bucket"),
                func.avg(Metric.cpu_percent),
                func.avg(Metric.ram_percent),
                func.avg(Metric.disk_percent),
                func.max(Metric.network_bytes_sent),
                func.max(Metric.network_bytes_recv),
                func.count(Metric.id),
            )
            .where(
                Metric.machine_id == machine_id,
                Metric.recorded_at >= window_start,
                Metric.recorded_at <= window_end,
            )
            .group_by(bucket_expr)
            .order_by(bucket_expr.desc())
            .limit(limit + 1)
        ).all()

        truncated = len(agg_rows) > limit
        bounded_agg = list(agg_rows[:limit])
        bounded_agg.reverse()

        points = []
        for bucket_val, avg_cpu, avg_ram, avg_disk, max_sent, max_recv, count in bounded_agg:
            if isinstance(bucket_val, datetime):
                ts = _normalize_utc(bucket_val)
            else:
                ts = datetime.fromtimestamp(int(bucket_val), tz=UTC)
            points.append(
                _filter_point_fields(
                    MetricHistoryPoint(
                        timestamp=ts,
                        cpu_percent=_round_opt(avg_cpu),
                        ram_percent=_round_opt(avg_ram),
                        disk_percent=_round_opt(avg_disk),
                        network_bytes_sent=int(max_sent) if max_sent is not None else None,
                        network_bytes_recv=int(max_recv) if max_recv is not None else None,
                        sample_count=int(count),
                    ),
                    resource,
                )
            )

    return MetricHistoryResponse(
        machine_id=machine_id,
        range=time_range,
        resource=resource,
        aggregation=aggregation,
        aggregation_interval_seconds=interval_seconds,
        window_start=window_start,
        window_end=window_end,
        limit=limit,
        truncated=truncated,
        summary=summary,
        points=points,
    )
