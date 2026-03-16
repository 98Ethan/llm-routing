# P0-A (Core Completion) + P0-B (LangGraph/LangSmith) — Implementation Log

## 1. Circuit Breaker

**New file:** `src/services/inference/circuit_breaker.py`

- `CircuitState` enum: `CLOSED`, `OPEN`, `HALF_OPEN`
- `CircuitBreakerOpenError` exception — raised when breaker is open, carries `provider` name and `retry_after` seconds
- `CircuitBreaker` class:
  - Constructor takes `failure_threshold` (default 5) and `recovery_timeout` (default 30s), matching `config.yaml` values at `policies.circuit_breaker`
  - `allow_request()` — returns `True` in CLOSED; in OPEN, checks if `recovery_timeout` has elapsed and transitions to HALF_OPEN; in HALF_OPEN allows one probe
  - `record_success()` — resets to CLOSED with `failure_count = 0`
  - `record_failure()` — increments failure count, trips to OPEN at threshold; in HALF_OPEN immediately returns to OPEN
  - `retry_after` property — returns seconds remaining before next probe attempt
- `CircuitBreakerRegistry` — dict-based container keyed by provider name, lazily creates breakers via `get(provider_name)`

**Modified:** `src/services/inference/inference_engine.py`

- Added imports: `CircuitBreakerRegistry`, `CircuitBreakerOpenError`
- In `__init__()`: reads `policies.circuit_breaker` from config, creates `self.circuit_breakers = CircuitBreakerRegistry(failure_threshold=..., recovery_timeout=...)`
- In `process_request()`:
  - Before calling provider: resolves `provider_name` from `model_provider_map`, calls `breaker.allow_request()`. If denied, raises `CircuitBreakerOpenError`
  - On successful response: calls `breaker.record_success()`
  - On exception (except `CircuitBreakerOpenError` which re-raises): calls `breaker.record_failure()`
  - `finally` block still records performance metrics as before

---

## 2. Complete `_score_performance`

**Modified:** `src/services/selector/selector.py`

- Added import: `PerformanceTracker`
- `ModelSelector.__init__()` now accepts optional `performance_tracker: PerformanceTracker`
- `_calculate_composite_score()` — replaced hardcoded `performance_score = 0.8` with call to `self._score_performance(model, context)`
- New `_score_performance()` implementation:
  - If no tracker: returns 0.5 (neutral)
  - Calls `self.performance_tracker.get_performance_summary(model.name, "medium")`
  - If empty summary (no data yet): returns 0.5
  - Otherwise computes: `0.6 * success_rate + 0.4 * latency_score`
  - `latency_score = max(0.0, 1.0 - (avg_latency_ms / latency_sla))`
  - SLA comes from `context.max_latency_ms` first, then falls back to `config.policies.latency_slas[tier]`, then 10000ms default
- Removed stale `balance_selection` function that was outside the class and referenced undefined `self`

**Modified:** `src/services/router.py`

- Changed `ModelSelector(self.config)` to `ModelSelector(self.config, self.performance_tracker)`

---

## 3. Quota Middleware

**New file:** `src/services/middleware/__init__.py` (empty)

**New file:** `src/services/middleware/quota.py`

- `QuotaMiddleware(BaseHTTPMiddleware)`:
  - Constructor takes `redis: Redis` and `tier_quotas: dict` (from `config.yaml` at `policies.quota_enforcement.tier_quotas`)
  - `dispatch()`:
    - Only intercepts `POST /v1/query`, passes through everything else
    - Parses request body JSON to extract `user_id` and `user_tier`
    - Checks Redis keys `quota:{user_id}:hourly` (TTL 3600s) and `quota:{user_id}:daily` (TTL = seconds until UTC midnight)
    - If either counter >= limit, returns HTTP 429 JSON: `{"detail": "Quota exceeded", "tier": "...", "limit": N, "window": "hourly|daily"}`
    - On pass-through, increments both counters in a pipeline and sets TTLs

**Modified:** `src/main.py`

- Added imports: `Redis`, `QuotaMiddleware`, `load_config`, `logging`
- After CORS middleware setup: loads tier quotas from config, creates `Redis.from_url(settings.redis_url)`, adds `QuotaMiddleware`. Wrapped in try/except so Redis being unavailable just logs a warning.
- In lifespan shutdown: closes Redis connection if present

---

## 4. Wire Kafka Producer

**Modified:** `src/services/pipelines/producer.py`

- Added `logging` import and logger
- Stored `bootstrap_servers` as `self._bootstrap_servers` for logging
- Added `async def start()` — calls `await self.producer.start()`
- Added `async def stop()` — calls `await self.producer.stop()`

**Modified:** `src/services/router.py`

- Added imports: `uuid`, `HighThroughputProducer`, `QueryEvent`
- In `__init__()`: creates `HighThroughputProducer(bootstrap_servers=settings.kafka_bootstrap_servers)` wrapped in try/except
- In `initialize()`: calls `await self.producer.start()`, sets `self.producer = None` on failure
- In `cleanup()`: calls `await self.producer.stop()`
- In `process_query()`: after successful response, calls `await self._publish_event(...)` with success=True. In except branch, calls with success=False and error_code.
- New `_publish_event()` method: builds `QueryEvent` from request/response data with `uuid4().hex` as query_id and epoch millis timestamp. Fire-and-forget — exceptions are logged but don't fail the request.

---

## 5. ClickHouse Sink Consumer

**New file:** `src/services/pipelines/clickhouse_sink.py`

- `ClickHouseSink` class:
  - Constructor takes `bootstrap_servers`, `clickhouse_url`, `group_id` (default "clickhouse-sink"), optional `schema_path`
  - `start()` — creates `AIOKafkaConsumer` on `llm.queries.raw` topic with Avro deserializer, manual offset commit
  - `stop()` — flushes remaining batch, stops consumer
  - `run()` — main loop using `consumer.getmany()`. Collects messages into `self._batch`, flushes when batch reaches 100 rows or 5s elapsed, then commits offsets
  - `_avro_deserializer()` — uses `fastavro.schemaless_reader` with the same parsed schema as the producer
  - `_map_to_row()` — maps QueryEvent fields to `query_logs` columns. Fields not in the event (e.g. `tokens_input`, `user_tier`, `model_provider`) get sensible defaults (0, "free", "")
  - `_flush()` / `_insert_rows()` — builds an INSERT VALUES statement and POSTs it to ClickHouse HTTP interface via `aiohttp`. String values are escaped. Timestamps are formatted as `'YYYY-MM-DD HH:MM:SS'`.

---

## 6. LangGraph StateGraph

**New file:** `src/services/graph.py`

- `RouterState(TypedDict, total=False)` — full pipeline state:
  - Input: `query`, `user_id`, `user_tier`, `context`, `max_tokens`, `temperature`
  - Pipeline: `classification`, `selected_model`, `model_score`, `inference_response`, `quality_assessment`, `response`, `retry_count`, `error`, `start_time`

- `build_router_graph()` — takes all 5 service instances (classifier, selector, compressor, inference_engine, quality_assurance), returns compiled `StateGraph`:

  **Nodes:**
  1. `classify` — calls `classifier.classify(state["query"])`, logs warning if confidence < 0.5 (placeholder for human-in-the-loop interrupt)
  2. `select_model` — builds `SelectionContext` from state, calls `selector.select_model()`
  3. `compress_context` — calls `compressor.compress()` only if context > 10k chars
  4. `infer` — builds `InferenceRequest`, calls `inference_engine.process_request()`
  5. `quality_check` — calls `quality_assurance.assess_quality()`
  6. `increment_retry` — bumps `retry_count` by 1
  7. `build_response` — constructs `QueryResponse` from `InferenceResponse` + timing

  **Edges:**
  ```
  START -> classify -> select_model -> compress_context -> infer -> quality_check
  quality_check --(conditional)--> increment_retry (if quality=="poor" AND retry_count < 2)
                                   build_response   (otherwise)
  increment_retry -> select_model  (retry loop)
  build_response -> END
  ```

**Modified:** `src/services/router.py`

- Added import: `build_router_graph`
- In `__init__()`: calls `build_router_graph(classifier, selector, compressor, inference_engine, quality_assurance)` to create `self.graph`
- `process_query()` replaced: now builds initial state dict and calls `await self.graph.ainvoke(initial_state)`, extracts `response` from result state. Kafka event publishing still happens after.

---

## 7. LangSmith Tracing

**Modified:** `src/config/settings.py`

- Added three new fields to `Settings`:
  - `langsmith_api_key: Optional[str]` — env var `LANGSMITH_API_KEY`
  - `langsmith_project: str` — defaults to `"llm-routing"`, env var `LANGSMITH_PROJECT`
  - `langsmith_tracing_enabled: bool` — defaults to `False`, env var `LANGSMITH_TRACING_ENABLED`

**Modified:** `src/main.py`

- New `_configure_langsmith()` function: if `langsmith_tracing_enabled` and `langsmith_api_key` are set, writes `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, and `LANGSMITH_TRACING_V2=true` to `os.environ`. LangGraph auto-traces when these env vars are present — no explicit SDK wiring needed.
- Called at the start of the `lifespan()` context manager (before `router_service.initialize()`)

---

## File Change Summary

| File | Action | Lines changed |
|------|--------|---------------|
| `src/services/inference/circuit_breaker.py` | NEW | ~85 lines |
| `src/services/inference/inference_engine.py` | MODIFIED | ~30 lines changed |
| `src/services/selector/selector.py` | MODIFIED | ~25 lines changed, ~15 lines removed |
| `src/services/middleware/__init__.py` | NEW | empty |
| `src/services/middleware/quota.py` | NEW | ~75 lines |
| `src/services/pipelines/producer.py` | MODIFIED | ~15 lines added |
| `src/services/pipelines/clickhouse_sink.py` | NEW | ~155 lines |
| `src/services/graph.py` | NEW | ~145 lines |
| `src/services/router.py` | MODIFIED | ~70 lines changed |
| `src/config/settings.py` | MODIFIED | 5 lines added |
| `src/main.py` | MODIFIED | ~25 lines added |
