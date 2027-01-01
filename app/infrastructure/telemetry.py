"""Prometheus metrics and optional OpenTelemetry tracing."""

from contextlib import AbstractContextManager
from typing import Any

from fastapi import FastAPI
from opentelemetry import trace
from prometheus_client import Counter, Histogram
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings

HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "path", "status"])
HTTP_LATENCY = Histogram("http_request_duration_seconds", "HTTP latency", ["method", "path"])
LLM_REQUESTS = Counter("llm_requests_total", "LLM calls", ["provider", "model", "task", "outcome"])
LLM_TOKENS = Counter("llm_tokens_total", "LLM tokens", ["provider", "model", "direction"])
LLM_LATENCY = Histogram(
    "llm_request_duration_seconds",
    "LLM latency",
    ["provider", "model", "task"],
    buckets=(0.5, 1, 2, 5, 10, 20, 40, 80, 160, 320),
)
ALERTS_INGESTED = Counter("alerts_ingested_total", "Alerts ingested", ["source", "outcome"])
LOGS_INGESTED = Counter("logs_ingested_total", "Log entries ingested", ["outcome"])

_tracer = trace.get_tracer("incidentiq")


def span(name: str, **attributes: Any) -> AbstractContextManager[trace.Span]:
    """Start a span; a no-op unless tracing is configured."""
    clean = {k: v for k, v in attributes.items() if v is not None}
    return _tracer.start_as_current_span(name, attributes=clean)


def configure_tracing(
    settings: Settings,
    *,
    service: str,
    engine: AsyncEngine | None = None,
    app: FastAPI | None = None,
) -> None:
    if not settings.otel_exporter_otlp_endpoint:
        return
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create(
            {"service.name": service, "deployment.environment.name": settings.app_env}
        )
    )
    endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/") + "/v1/traces"
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    if engine is not None:
        SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)
    if app is not None:
        FastAPIInstrumentor.instrument_app(app, excluded_urls="health,metrics")
