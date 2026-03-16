from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from fastavro import parse_schema

ROOT_DIR = Path(__file__).resolve().parents[3]
INFRA_KAFKA_DIR = ROOT_DIR / "src" / "infra" / "kafka"
DEFAULT_TOPICS_PATH = INFRA_KAFKA_DIR / "topics.yaml"
DEFAULT_QUERY_EVENT_SCHEMA_PATH = INFRA_KAFKA_DIR / "query_event.avsc"
QUERY_TOPIC = "llm.queries.raw"
METRICS_TOPIC = "llm.metrics.aggregated"


def load_topics_config(path_override: Optional[str] = None) -> Dict[str, Any]:
    config_path = Path(path_override) if path_override else DEFAULT_TOPICS_PATH
    if not config_path.exists():
        raise FileNotFoundError(f"Kafka topics config not found: {config_path}")

    with config_path.open("r", encoding="utf-8") as fh:
        config = yaml.safe_load(fh) or {}

    topics = config.get("topics")
    if not topics or QUERY_TOPIC not in topics:
        raise ValueError(
            f"Kafka topic configuration missing entry for {QUERY_TOPIC} in {config_path}"
        )
    return config


def load_query_event_schema(path_override: Optional[str] = None) -> Dict[str, Any]:
    schema_path = Path(path_override) if path_override else DEFAULT_QUERY_EVENT_SCHEMA_PATH
    if not schema_path.exists():
        raise FileNotFoundError(f"QueryEvent schema not found: {schema_path}")

    with schema_path.open("r", encoding="utf-8") as fh:
        schema_dict = json.load(fh)

    return parse_schema(schema_dict)
