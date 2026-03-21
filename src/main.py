import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
import uvicorn
from redis.asyncio import Redis

from src.config.settings import settings

logger = logging.getLogger(__name__)


def _configure_langsmith() -> None:
    """Set LangSmith env vars before LangGraph initializes (avoids caching issues)."""
    import os

    if not (settings.langsmith_tracing and settings.langsmith_api_key):
        logger.info("LangSmith tracing disabled")
        return

    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project

    logger.info(
        "LangSmith tracing enabled (project=%s)",
        settings.langsmith_project,
    )


# Configure LangSmith BEFORE importing LangGraph-dependent modules
_configure_langsmith()

from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

from src.models.requests import QueryRequest
from src.models.responses import QueryResponse
from src.services.router import RouterService
from src.services.middleware.quota import QuotaMiddleware
from src.services.pipelines.clickhouse_sink import ClickHouseSink
from src.services.pipelines.metrics_sink import MetricsSink
from src.utils.config_loader import load_config
import src.utils.metrics  # noqa: F401 — initializes OTel tracer provider on import

# Dependency injection
router_service = RouterService()

# Kafka consumers (optional — degrade gracefully if unavailable)
clickhouse_sink: ClickHouseSink | None = None
metrics_sink: MetricsSink | None = None
_sink_tasks: list[asyncio.Task] = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    global clickhouse_sink, metrics_sink

    # Startup
    await router_service.initialize()
    await _start_sinks()
    yield
    # Shutdown
    await _stop_sinks()
    await router_service.cleanup()
    if hasattr(app.state, "redis") and app.state.redis:
        await app.state.redis.close()


async def _start_sinks() -> None:
    """Start Kafka consumer sinks as background tasks."""
    global clickhouse_sink, metrics_sink

    try:
        clickhouse_sink = ClickHouseSink(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            clickhouse_url=settings.clickhouse_url,
        )
        await clickhouse_sink.start()
        _sink_tasks.append(asyncio.create_task(clickhouse_sink.run()))
        logger.info("ClickHouseSink started")
    except Exception:
        logger.warning("ClickHouseSink start failed — raw event ingestion disabled")
        clickhouse_sink = None

    try:
        metrics_sink = MetricsSink(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            clickhouse_url=settings.clickhouse_url,
        )
        await metrics_sink.start()
        _sink_tasks.append(asyncio.create_task(metrics_sink.run()))
        logger.info("MetricsSink started")
    except Exception:
        logger.warning("MetricsSink start failed — aggregated metrics ingestion disabled")
        metrics_sink = None


async def _stop_sinks() -> None:
    """Stop all running Kafka consumer sinks."""
    global clickhouse_sink, metrics_sink

    for sink, name in [(clickhouse_sink, "ClickHouseSink"), (metrics_sink, "MetricsSink")]:
        if sink:
            try:
                await sink.stop()
            except Exception:
                logger.warning("%s stop failed", name)

    for task in _sink_tasks:
        task.cancel()
    _sink_tasks.clear()
    clickhouse_sink = None
    metrics_sink = None

# Initialize FastAPI app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Enterprise-grade LLM routing platform",
    lifespan=lifespan,
)

# OTel auto-instrumentation — creates HTTP spans for every request
FastAPIInstrumentor.instrument_app(app)

# Add middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add quota middleware (Redis-based rate limiting)
try:
    _config = load_config()
    _tier_quotas = _config.get("policies", {}).get("quota_enforcement", {}).get("tier_quotas", {})
    _redis = Redis.from_url(settings.redis_url, decode_responses=True)
    app.state.redis = _redis
    app.add_middleware(QuotaMiddleware, redis=_redis, tier_quotas=_tier_quotas)
except Exception:
    logger.warning("Redis unavailable — quota middleware disabled")

async def get_router_service() -> RouterService:
    return router_service


# Routes
@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": settings.app_version}


@app.get("/metrics")
async def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/v1/query", response_model=QueryResponse)
async def process_query(
    request: QueryRequest,
    router: RouterService = Depends(get_router_service),
):
    try:
        response = await router.process_query(request)
        return response
    except Exception as e:  # pragma: no cover - simple passthrough
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
    )
