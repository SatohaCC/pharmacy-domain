"""OpenTelemetry 計装・W3C traceparent 相関・SQLAlchemy スパンの統合テスト。"""

from __future__ import annotations

import io
import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from app.infrastructure.config import Settings, load_settings
from app.infrastructure.logging import JsonLogFormatter
from app.infrastructure.telemetry import normalize_otlp_traces_endpoint
from app.main import create_app
from tests.sqlite_template import prepare_head_sqlite_db


def test_otel_fastapi_span_and_traceparent_log_correlation() -> None:
    """W3C traceparent が継承され、JSON ログへ trace_id / span_id が相関出力されること。"""
    exporter = InMemorySpanExporter()
    app = create_app(
        Settings(log_level="INFO", otel_enabled=True, service_name="pharmacy-test"),
        span_exporter=exporter,
    )

    stream = io.StringIO()
    logger = logging.getLogger("app")
    stream_handler = logging.StreamHandler(stream)
    stream_handler.setFormatter(JsonLogFormatter())
    logger.addHandler(stream_handler)

    trace_id_hex = "4bf92f3577b34da6a3ce929d0e0e4736"
    traceparent = f"00-{trace_id_hex}-00f067aa0ba902b7-01"

    try:
        with TestClient(app) as client:
            response = client.get("/api/health", headers={"traceparent": traceparent})
    finally:
        logger.removeHandler(stream_handler)

    assert response.status_code == 200
    spans = exporter.get_finished_spans()
    server_spans = [span for span in spans if span.kind == SpanKind.SERVER]
    assert len(server_spans) == 1
    server_span = server_spans[0]
    assert server_span.context is not None
    assert f"{server_span.context.trace_id:032x}" == trace_id_hex

    entries = [json.loads(line) for line in stream.getvalue().strip().splitlines()]
    access_entry = entries[-1]
    assert access_entry["trace_id"] == trace_id_hex
    assert access_entry["span_id"] == f"{server_span.context.span_id:016x}"


def test_otel_sqlalchemy_span_does_not_leak_sensitive_values(tmp_path: Path) -> None:
    """SQLAlchemy スパンが記録され、リクエスト内の秘密パスワードがスパンに含まれないこと。"""
    db_path = prepare_head_sqlite_db(tmp_path / "otel_sql.db")
    exporter = InMemorySpanExporter()
    app = create_app(
        Settings(database_path=str(db_path), otel_enabled=True),
        span_exporter=exporter,
    )
    secret_password = "SuperSecretPassword!123"

    with TestClient(app) as client:
        response = client.post(
            "/api/auth/login",
            json={
                "scope_type": "vendor",
                "email": "user@example.com",
                "password": secret_password,
            },
        )

    assert response.status_code in (401, 404)
    spans = exporter.get_finished_spans()
    assert any(span.kind == SpanKind.SERVER for span in spans)
    assert any(
        span.attributes is not None
        and ("db.system" in span.attributes or "db.statement" in span.attributes)
        for span in spans
    )

    for span in spans:
        assert secret_password not in span.name
        if span.attributes:
            for value in span.attributes.values():
                assert secret_password not in str(value)
        for event in span.events:
            assert secret_password not in event.name
            if event.attributes:
                for value in event.attributes.values():
                    assert secret_password not in str(value)


def test_otel_disabled_by_default_keeps_json_logs_clean() -> None:
    """OTel 無効時は JSON ログに trace_id / span_id が混入しないこと。"""
    app = create_app(Settings(log_level="INFO", otel_enabled=False))

    stream = io.StringIO()
    logger = logging.getLogger("app")
    stream_handler = logging.StreamHandler(stream)
    stream_handler.setFormatter(JsonLogFormatter())
    logger.addHandler(stream_handler)

    try:
        with TestClient(app) as client:
            response = client.get("/api/health")
    finally:
        logger.removeHandler(stream_handler)

    assert response.status_code == 200
    entries = [json.loads(line) for line in stream.getvalue().strip().splitlines()]
    access_entry = entries[-1]
    assert "trace_id" not in access_entry
    assert "span_id" not in access_entry


def test_load_settings_otel_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    """OTel 設定の環境変数解釈とエンドポイント正規化が仕様通りであること。"""
    monkeypatch.delenv("OTEL_ENABLED", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    monkeypatch.delenv("OTEL_SERVICE_NAME", raising=False)

    default_settings = load_settings()
    assert default_settings.otel_enabled is False
    assert default_settings.effective_otel_service_name == "template-backend"

    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:4318")
    monkeypatch.setenv("OTEL_SERVICE_NAME", "custom-svc")
    endpoint_enabled_settings = load_settings()
    assert endpoint_enabled_settings.otel_enabled is True
    assert endpoint_enabled_settings.effective_otel_service_name == "custom-svc"

    monkeypatch.setenv("OTEL_ENABLED", "false")
    explicit_disabled_settings = load_settings()
    assert explicit_disabled_settings.otel_enabled is False

    assert normalize_otlp_traces_endpoint("http://127.0.0.1:4318/") == (
        "http://127.0.0.1:4318/v1/traces"
    )
    assert normalize_otlp_traces_endpoint("http://127.0.0.1:4318/v1/traces") == (
        "http://127.0.0.1:4318/v1/traces"
    )
