"""
Async Kafka consumer that reads JSON aggregated metrics from
llm.metrics.aggregated and batch-inserts into ClickHouse realtime_metrics.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from aiokafka import AIOKafkaConsumer

from .kafka_config import METRICS_TOPIC

logger = logging.getLogger(__name__)

BATCH_SIZE = 50
FLUSH_INTERVAL_SECONDS = 5.0
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 1.0


class MetricsSink:
    """Consumes JSON-encoded aggregated metrics from Kafka and writes them to ClickHouse."""

    def __init__(
        self,
        bootstrap_servers: List[str],
        clickhouse_url: str,
        group_id: str = "metrics-sink",
    ):
        self._bootstrap_servers = bootstrap_servers
        self._clickhouse_url = clickhouse_url
        self._group_id = group_id
        self._consumer: Optional[AIOKafkaConsumer] = None
        self._batch: List[Dict[str, Any]] = []
        self._running = False

    async def start(self) -> None:
        self._consumer = AIOKafkaConsumer(
            METRICS_TOPIC,
            bootstrap_servers=self._bootstrap_servers,
            group_id=self._group_id,
            auto_offset_reset="earliest",
            enable_auto_commit=False,
            max_poll_records=BATCH_SIZE,
            value_deserializer=lambda raw: json.loads(raw),
        )
        await self._consumer.start()
        self._running = True
        logger.info("MetricsSink consumer started")

    async def stop(self) -> None:
        self._running = False
        if self._batch:
            await self._flush()
        if self._consumer:
            await self._consumer.stop()
        logger.info("MetricsSink consumer stopped")

    async def run(self) -> None:
        """Main consume loop — call after start()."""
        last_flush = asyncio.get_event_loop().time()

        while self._running:
            try:
                records = await self._consumer.getmany(
                    timeout_ms=int(FLUSH_INTERVAL_SECONDS * 1000)
                )
                for _tp, messages in records.items():
                    for msg in messages:
                        self._batch.append(msg.value)

                now = asyncio.get_event_loop().time()
                if len(self._batch) >= BATCH_SIZE or (
                    self._batch and now - last_flush >= FLUSH_INTERVAL_SECONDS
                ):
                    await self._flush()
                    await self._consumer.commit()
                    last_flush = now

            except Exception:
                logger.exception("Error in MetricsSink consume loop")
                await asyncio.sleep(1)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _flush(self) -> None:
        if not self._batch:
            return

        rows = [self._map_to_row(event) for event in self._batch]
        count = len(rows)
        self._batch.clear()

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                await self._insert_rows(rows)
                logger.info("Flushed %d metrics rows to ClickHouse", count)
                return
            except Exception:
                if attempt < MAX_RETRIES:
                    backoff = RETRY_BACKOFF_BASE * (2 ** (attempt - 1))
                    logger.warning(
                        "ClickHouse insert attempt %d/%d failed, retrying in %.1fs",
                        attempt, MAX_RETRIES, backoff,
                    )
                    await asyncio.sleep(backoff)
                else:
                    logger.exception(
                        "Dead-letter: failed to insert %d metrics rows after %d retries",
                        count, MAX_RETRIES,
                    )

    @staticmethod
    def _map_to_row(event: Dict[str, Any]) -> Dict[str, Any]:
        """Map a JSON aggregated metric to the realtime_metrics column set."""
        return {
            "window_start": event["window_start"],
            "window_end": event["window_end"],
            "selected_model": event["selected_model"],
            "query_count": event["query_count"],
            "avg_latency": event["avg_latency"],
            "total_cost": event["total_cost"],
            "success_rate": event["success_rate"],
        }

    async def _insert_rows(self, rows: List[Dict[str, Any]]) -> None:
        """Insert rows into ClickHouse via HTTP interface."""
        import aiohttp

        columns = list(rows[0].keys())
        col_header = ",".join(columns)

        value_lines: List[str] = []
        for row in rows:
            vals = []
            for col in columns:
                v = row[col]
                if isinstance(v, str):
                    escaped = v.replace("\\", "\\\\").replace("'", "\\'")
                    vals.append(f"'{escaped}'")
                else:
                    vals.append(str(v))
            value_lines.append(f"({','.join(vals)})")

        query = (
            f"INSERT INTO llm_analytics.realtime_metrics ({col_header}) VALUES "
            + ",".join(value_lines)
        )

        url = self._clickhouse_url.rstrip("/")
        async with aiohttp.ClientSession() as session:
            async with session.post(url, data=query) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    raise RuntimeError(
                        f"ClickHouse insert failed ({resp.status}): {body}"
                    )
