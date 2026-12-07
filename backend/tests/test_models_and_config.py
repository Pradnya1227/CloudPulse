from app.core.config import Settings
from app.models import Alert, AlertThreshold, Base, Machine, Metric


def test_default_settings_match_approved_configuration() -> None:
    settings = Settings(
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        SECRET_KEY="a" * 32,
        ADMIN_PASSWORD_HASH="hash",
    )
    assert settings.PUBLIC_READ_ONLY_DASHBOARD is False
    assert settings.DEFAULT_HEARTBEAT_TIMEOUT_SECONDS == 45
    assert settings.CORS_ORIGINS == ["http://localhost:5173"]
    assert settings.METRICS_RETENTION_DAYS == 30


def test_cors_origins_parses_comma_separated_and_json() -> None:
    s_csv = Settings(
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        SECRET_KEY="a" * 32,
        ADMIN_PASSWORD_HASH="hash",
        CORS_ORIGINS="http://localhost:5173, https://cloudpulse.vercel.app",
    )
    assert s_csv.CORS_ORIGINS == ["http://localhost:5173", "https://cloudpulse.vercel.app"]

    s_json = Settings(
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        SECRET_KEY="a" * 32,
        ADMIN_PASSWORD_HASH="hash",
        CORS_ORIGINS='["https://cloudpulse.vercel.app"]',
    )
    assert s_json.CORS_ORIGINS == ["https://cloudpulse.vercel.app"]


def test_orm_metadata_contains_all_expected_tables_and_indexes() -> None:
    table_names = set(Base.metadata.tables.keys())
    assert table_names == {"machines", "metrics", "alert_thresholds", "alerts"}

    machine_indexes = {idx.name for idx in Machine.__table__.indexes}
    assert "ix_machines_last_seen_at" in machine_indexes

    metric_indexes = {idx.name for idx in Metric.__table__.indexes}
    assert {"ix_metrics_machine_recorded_at", "ix_metrics_recorded_at"} <= metric_indexes

    threshold_indexes = {idx.name for idx in AlertThreshold.__table__.indexes}
    assert {
        "uq_threshold_global_resource",
        "uq_threshold_machine_resource",
    } <= threshold_indexes

    alert_indexes = {idx.name for idx in Alert.__table__.indexes}
    assert {
        "uq_alerts_open_machine_resource",
        "ix_alerts_status_triggered_at",
        "ix_alerts_machine_triggered_at",
    } <= alert_indexes
