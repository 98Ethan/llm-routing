"""
Observability setup: OpenTelemetry tracing.

OTel traces   → OTLP exporter → OTel Collector → Tempo
"""

import logging

# ---------------------------------------------------------------------------
# OpenTelemetry — distributed tracing
# ---------------------------------------------------------------------------
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.resources import Resource

from src.config.settings import settings

logger = logging.getLogger(__name__)

# ===== OpenTelemetry setup =================================================

_OTEL_ENDPOINT = settings.otel_exporter_otlp_endpoint or ""


def _init_tracer_provider() -> TracerProvider:
    """Create and register a TracerProvider with OTLP exporter if endpoint is set."""
    resource = Resource.create({
        "service.name": "llm-router",
        "service.version": "1.0.0",
    })
    provider = TracerProvider(resource=resource)

    if _OTEL_ENDPOINT:
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter,
        )
        exporter = OTLPSpanExporter(endpoint=_OTEL_ENDPOINT)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        logger.info("OTel tracing enabled (endpoint=%s)", _OTEL_ENDPOINT)
    else:
        logger.info("OTel tracing disabled (OTEL_EXPORTER_OTLP_ENDPOINT not set)")

    trace.set_tracer_provider(provider)
    return provider


tracer_provider = _init_tracer_provider()


def get_tracer(name: str) -> trace.Tracer:
    """Return a tracer scoped to the given module name."""
    return trace.get_tracer(name)


# ===== Prometheus metrics ====================================================

from prometheus_client import Counter, Histogram, Gauge

REQUEST_DURATION = Histogram(
    "llm_request_duration_seconds",
    "End-to-end request latency",
    labelnames=["model", "tier", "query_type"],
    buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0],
)

TOKENS_TOTAL = Counter(
    "llm_tokens_total",
    "Token count by direction and model",
    labelnames=["direction", "model"],
)

COST_CENTS_TOTAL = Counter(
    "llm_cost_cents_total",
    "Cumulative cost in cents",
    labelnames=["model", "tier"],
)

QUALITY_SCORE = Histogram(
    "llm_quality_score",
    "Quality assessment scores",
    labelnames=["model"],
    buckets=[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
)

CIRCUIT_BREAKER_STATE = Gauge(
    "llm_circuit_breaker_state",
    "Circuit breaker state (1=closed, 0.5=half_open, 0=open)",
    labelnames=["provider"],
)
