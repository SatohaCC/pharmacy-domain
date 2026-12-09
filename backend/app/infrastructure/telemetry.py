"""OpenTelemetry トレーシングの初期化・SQLAlchemy 計装・終了処理。"""

from collections.abc import Callable
from dataclasses import dataclass

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor  # type: ignore[import-untyped]
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter
from sqlalchemy.engine import Engine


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
        tracer_provider.add_span_processor(SimpleSpanProcessor(span_exporter))
    elif otlp_endpoint is not None and otlp_endpoint.strip():
        exporter = OTLPSpanExporter(endpoint=normalize_otlp_traces_endpoint(otlp_endpoint))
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
