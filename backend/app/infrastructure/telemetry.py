"""OpenTelemetry トレーシングの初期化・SQLAlchemy 計装・終了処理。"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor  # type: ignore[import-untyped]
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Event, ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.trace import Status, StatusCode
from sqlalchemy.engine import Engine

_DB_SPAN_ATTRIBUTE_KEYS = frozenset(
    {"db.system", "db.system.name", "db.statement", "db.query.text"}
)
_DB_ERROR_KEYWORDS = ("sqlalchemy", "psycopg", "sqlite3")
_REDACTED_DB_ERROR_DESCRIPTION = "database_error_redacted"


def _contains_db_error_keyword(text: object) -> bool:
    if not isinstance(text, str):
        return False
    lowered = text.lower()
    return any(keyword in lowered for keyword in _DB_ERROR_KEYWORDS)


def _sanitize_event(event: Event, *, force_redact: bool) -> Event:
    """例外イベントに含まれる生 DB エラーメッセージとスタックトレースを除去する。"""
    if event.name != "exception":
        return event

    attrs = dict(event.attributes or {})
    has_db_keyword = (
        _contains_db_error_keyword(attrs.get("exception.type"))
        or _contains_db_error_keyword(attrs.get("exception.message"))
        or _contains_db_error_keyword(attrs.get("exception.stacktrace"))
    )
    if not (force_redact or has_db_keyword):
        return event

    attrs["exception.message"] = _REDACTED_DB_ERROR_DESCRIPTION
    attrs.pop("exception.stacktrace", None)
    return Event(
        name=event.name,
        attributes=attrs,
        timestamp=event.timestamp,
    )


def _sanitize_span(span: ReadableSpan) -> ReadableSpan:
    """エクスポート前に DB 関連スパンのエラー詳細をサニタイズする。"""
    attrs = span.attributes or {}
    is_db_span = any(key in attrs for key in _DB_SPAN_ATTRIBUTE_KEYS)
    should_redact_status = span.status.status_code == StatusCode.ERROR and (
        is_db_span or _contains_db_error_keyword(span.status.description)
    )

    new_status = (
        Status(StatusCode.ERROR, _REDACTED_DB_ERROR_DESCRIPTION)
        if should_redact_status
        else span.status
    )
    new_events = tuple(_sanitize_event(event, force_redact=is_db_span) for event in span.events)
    if not should_redact_status and all(
        new_event is old_event for new_event, old_event in zip(new_events, span.events, strict=True)
    ):
        return span

    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=span.attributes,
        events=new_events,
        links=span.links,
        kind=span.kind,
        status=new_status,
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


class _SanitizingSpanExporter(SpanExporter):
    """エクスポート直前に DB エラー詳細をサニタイズする SpanExporter ラッパー。"""

    def __init__(self, inner: SpanExporter) -> None:
        self._inner = inner

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        sanitized = [_sanitize_span(span) for span in spans]
        return self._inner.export(sanitized)

    def shutdown(self) -> None:
        self._inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return self._inner.force_flush(timeout_millis)


def normalize_otlp_traces_endpoint(endpoint: str) -> str:
    """OTLP/HTTP のベース URL から `/v1/traces` エンドポイントを正規化する。"""
    normalized = endpoint.strip().rstrip("/")
    if normalized.endswith("/v1/traces"):
        return normalized
    return f"{normalized}/v1/traces"


def build_tracer_provider(
    *,
    service_name: str,
    otlp_endpoint: str | None = None,
    span_exporter: SpanExporter | None = None,
) -> TracerProvider:
    """設定またはテスト用エクスポータに応じた TracerProvider を構築する。"""
    resource = Resource.create({"service.name": service_name})
    tracer_provider = TracerProvider(resource=resource)
    if span_exporter is not None:
        tracer_provider.add_span_processor(
            SimpleSpanProcessor(_SanitizingSpanExporter(span_exporter))
        )
    elif otlp_endpoint is not None and otlp_endpoint.strip():
        exporter = _SanitizingSpanExporter(
            OTLPSpanExporter(endpoint=normalize_otlp_traces_endpoint(otlp_endpoint))
        )
        tracer_provider.add_span_processor(BatchSpanProcessor(exporter))
    return tracer_provider


def instrument_sqlalchemy_engine(engine: Engine, tracer_provider: TracerProvider) -> None:
    """指定された SQLAlchemy Engine に OpenTelemetry 計装を適用する。"""
    SQLAlchemyInstrumentor().instrument(
        engine=engine,
        tracer_provider=tracer_provider,
        enable_commenter=False,
    )


@dataclass(slots=True)
class TelemetryHandle:
    """アプリ終了時に計装解除と TracerProvider フラッシュを行うリソースハンドル。"""

    engine: Engine
    tracer_provider: TracerProvider
    on_close: Callable[[], None] | None = None

    def close(self) -> None:
        """SQLAlchemy 計装解除・FastAPI 計装解除・TracerProvider 終了を実行する。"""
        try:
            SQLAlchemyInstrumentor().uninstrument(engine=self.engine)
        finally:
            try:
                if self.on_close is not None:
                    self.on_close()
            finally:
                self.tracer_provider.shutdown()
