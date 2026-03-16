# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

LLM routing platform that classifies user queries and routes them to the optimal LLM provider (OpenAI, Anthropic, or self-hosted vLLM) based on query type, user tier, cost constraints, and performance requirements. Built with FastAPI, Kafka, ClickHouse, and PostgreSQL.

## Development Commands

```bash
# Start the FastAPI server (port 8080)
uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload

# Start infrastructure (ClickHouse, Kafka, Redis, PostgreSQL, Flink)
docker-compose up -d

# No requirements.txt or pyproject.toml exists yet — dependencies are managed manually
```

## Required Environment Variables

Settings are loaded via Pydantic BaseSettings from `.env` (see `src/config/settings.py`):
- `DATABASE_URL`, `CLICKHOUSE_URL`, `REDIS_URL` — required, no defaults
- `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` — optional, for provider access
- `KAFKA_BOOTSTRAP_SERVERS` — defaults to `localhost:9092`
- `API_HOST` / `API_PORT` — defaults to `0.0.0.0:8080`

## Architecture

### Request Pipeline (RouterService)

```
POST /v1/query → RouterService.process_query():
  1. Classification  → MultiStageClassifier (pattern → semantic → ensemble)
  2. Model Selection → ModelSelector (weighted scoring across 5 dimensions)
  3. Inference       → InferenceEngine (routes to OpenAI/Anthropic/vLLM provider)
  4. Quality Check   → QualityAssurance (length, relevance, coherence, safety)
  5. Response        → QueryResponse
```

### Key Modules

- **`src/services/router.py`** — `RouterService` orchestrates the full pipeline. Instantiated once and injected via FastAPI `Depends()`.
- **`src/services/classifiers/`** — 3-stage query classification: `PatternBasedClassifier` (regex, fast) → `SemanticClassifier` (sentence-transformers MiniLM-L6-v2) → `EnsembleClassifier`. Pattern classifier exits early at 0.85+ confidence.
- **`src/services/selector/selector.py`** — `ModelSelector` scores models across capability (35%), cost (25%), performance (20%), availability (15%), quality (5%). Cost sensitivity varies by user tier.
- **`src/services/inference/`** — `InferenceEngine` with `BaseProvider` abstraction. Providers: `OpenAIProvider`, `AnthropicProvider`, `VLLMProvider`. Includes `ContextCompressor` for token reduction.
- **`src/services/analytics/`** — `QualityAssurance` (4 checkers), `PerformanceTracker` (in-memory metrics with short/medium/long windows), caches.
- **`src/services/pipelines/`** — Kafka event streaming: `HighThroughputProducer` (Avro), `ScalableConsumerGroup`, `DataEnrichmentProcessor` (user/model/geo enrichment).

### Data/Infra Layer

- **`src/infra/clickhouse/schemas/`** — SQL init scripts mounted into ClickHouse container. Main table: `query_logs` (partitioned by month, 90-day TTL). Two materialized views for hourly model stats and daily user stats.
- **`src/infra/kafka/`** — `topics.yaml` defines 4 topics (queries.raw, responses.enriched, metrics.real_time, errors.debug). Avro schema in `query_event.avsc`.
- **`src/config/config.yaml`** — Model definitions (7 models with cost/context/capabilities), routing policies, tier quotas/SLAs, optimization params.

### Query Types

`QueryType` enum in `src/models/classification.py`: `CODE_GENERATION`, `DATA_ANALYSIS`, `CREATIVE_WRITING`, `GENERAL_CHAT`.

### User Tiers

`UserTier` enum in `src/models/requests.py`: `free`, `premium`, `enterprise`. Affects cost budgets, latency SLAs, and daily quotas (defined in config.yaml).

## Conventions

- All I/O is async (`AsyncOpenAI`, `AsyncAnthropic`, `aiokafka`)
- Pydantic models for API request/response validation; dataclasses for internal structures
- Services follow naming: `*Service`, `*Provider`, `*Classifier`, `*Tracker`
- Config loaded from YAML via `src/utils/config_loader.py`; env vars via Pydantic `BaseSettings`
- Commit messages use conventional format (`fix:`, `refactor:`, `add:`)

## API Endpoints

- `GET /health` — returns `{"status": "healthy", "version": "1.0.0"}`
- `POST /v1/query` — main routing endpoint, accepts `QueryRequest`, returns `QueryResponse`
