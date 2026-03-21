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
