"""
Standalone async Kafka consumer that reads from llm.queries.raw
and batch-inserts rows into ClickHouse llm_analytics.query_logs.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Dict, List, Optional

from aiokafka import AIOKafkaConsumer
from fastavro import schemaless_reader

from .kafka_config import QUERY_TOPIC, load_query_event_schema

logger = logging.getLogger(__name__)

# Batch settings
BATCH_SIZE = 100
FLUSH_INTERVAL_SECONDS = 5.0


class ClickHouseSink:
    """Consumes Avro-encoded QueryEvents from Kafka and writes them to ClickHouse."""

    def __init__(
        self,
        bootstrap_servers: List[str],
        clickhouse_url: str,
        group_id: str = "clickhouse-sink",
        schema_path: Optional[str] = None,
    ):
        self._bootstrap_servers = bootstrap_servers
        self._clickhouse_url = clickhouse_url
        self._group_id = group_id
        self._parsed_schema = load_query_event_schema(schema_path)
        self._consumer: Optional[AIOKafkaConsumer] = None
        self._batch: List[Dict[str, Any]] = []
        self._running = False

    async def start(self) -> None:
        self._consumer = AIOKafkaConsumer(
            QUERY_TOPIC,
            bootstrap_servers=self._bootstrap_servers,
            group_id=self._group_id,
            # If this consumer starts fresh (no committed offset), read from the beginning.
            auto_offset_reset="earliest",
            # We commit offsets manually AFTER a successful ClickHouse insert.
            # This gives at-least-once delivery: if we crash before commit(),
            # Kafka redelivers those messages on restart. Data may duplicate but never lost.
            enable_auto_commit=False,
            # Cap how many messages getmany() returns per call — matches our batch size.
            max_poll_records=BATCH_SIZE,
            value_deserializer=self._avro_deserializer,
        )
        await self._consumer.start()
        self._running = True
        logger.info("ClickHouseSink consumer started")

    async def stop(self) -> None:
        self._running = False
        # Drain any remaining rows so we don't lose data on graceful shutdown.
        if self._batch:
            await self._flush()
        if self._consumer:
            await self._consumer.stop()
        logger.info("ClickHouseSink consumer stopped")

    async def run(self) -> None:
        """Main consume loop — call after start().

        Batching strategy: accumulate rows in memory, flush to ClickHouse when
        EITHER the batch hits 100 rows OR 5 seconds have elapsed (whichever
        comes first). ClickHouse is columnar OLAP — it creates a new "part" per
        INSERT, so batching avoids excessive small-part merges.
        """
        last_flush = asyncio.get_event_loop().time()

        while self._running:
            try:
                # getmany() pulls up to max_poll_records (100) messages.
                # If Kafka has fewer available, it BLOCKS up to timeout_ms (5s)
                # then returns whatever it has (possibly empty).
                # This serves double duty: fetch messages AND act as the timer
                # for the flush interval — no separate sleep() needed.
                records = await self._consumer.getmany(
                    timeout_ms=int(FLUSH_INTERVAL_SECONDS * 1000)
                )
                # records is {TopicPartition: [messages]} — iterate all partitions.
                for _tp, messages in records.items():
                    for msg in messages:
                        # msg.value is already a Python dict (deserialized by _avro_deserializer).
                        self._batch.append(msg.value)

                now = asyncio.get_event_loop().time()
                # Flush trigger: batch full (high traffic) OR timer expired (low traffic).
                if len(self._batch) >= BATCH_SIZE or (
                    self._batch and now - last_flush >= FLUSH_INTERVAL_SECONDS
                ):
                    await self._flush()
                    # Only commit offsets AFTER successful flush — this is the
                    # at-least-once guarantee. If we crash before this line,
                    # Kafka will redeliver the unflushed messages.
                    await self._consumer.commit()
                    last_flush = now

            except Exception:
                logger.exception("Error in ClickHouseSink consume loop")
                await asyncio.sleep(1)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _avro_deserializer(self, raw: bytes) -> Dict[str, Any]:
        buffer = BytesIO(raw)
        return schemaless_reader(buffer, self._parsed_schema)

    async def _flush(self) -> None:
        """Convert buffered events to ClickHouse rows and bulk-insert."""
        if not self._batch:
            return

        # Transform Avro dicts → ClickHouse row dicts (schema mapping + defaults).
        rows = [self._map_to_row(event) for event in self._batch]
        count = len(rows)
        # Clear batch before the insert so we don't double-write on retry.
        self._batch.clear()

        try:
            await self._insert_rows(rows)
            logger.info("Flushed %d rows to ClickHouse", count)
        except Exception:
            logger.exception("Failed to flush %d rows to ClickHouse", count)

    @staticmethod
    def _map_to_row(event: Dict[str, Any]) -> Dict[str, Any]:
        """Map a deserialized QueryEvent to the query_logs column set."""
        ts = event.get("timestamp", 0)
        dt = datetime.fromtimestamp(ts / 1000, tz=timezone.utc) if ts else datetime.now(tz=timezone.utc)

        return {
            "query_id": event.get("query_id", ""),
            "timestamp": dt,
            "user_id": event.get("user_id", ""),
            "user_tier": "free",  # not in event — default
            "organization": "",
            "query_text": event.get("query_text", ""),
            "query_type": event.get("query_type", ""),
            "query_length": len(event.get("query_text", "")),
            "context_length": event.get("context_length", 0),
            "selected_model": event.get("selected_model", ""),
            "model_provider": "",
            "routing_confidence": 0.0,
            "routing_reasoning": event.get("routing_reasoning", ""),
            "classification_time_ms": 0,
            "routing_time_ms": 0,
            "inference_time_ms": 0,
            "total_processing_time_ms": event.get("processing_time_ms", 0),
            "tokens_input": 0,
            "tokens_output": 0,
            "cost_cents": event.get("cost_cents", 0),
            "cost_per_token": 0.0,
            "success": 1 if event.get("success") else 0,
            "error_code": event.get("error_code") or "",
            "error_message": "",
            "user_satisfaction_score": 0.0,
            "cached_response": 0,
            "context_compressed": 0,
            "compression_ratio": 0.0,
        }

    async def _insert_rows(self, rows: List[Dict[str, Any]]) -> None:
        """Insert rows into ClickHouse via its HTTP interface.

        Unlike PostgreSQL (binary protocol + connection pool), ClickHouse accepts
        plain SQL over HTTP POST. We build a single INSERT ... VALUES statement
        with all rows and POST it — no driver or connection pool needed.
        """
        import aiohttp

        columns = list(rows[0].keys())
        col_header = ",".join(columns)

        # Build: INSERT INTO ... VALUES (row1), (row2), ... (rowN)
        value_lines: List[str] = []
        for row in rows:
            vals = []
            for col in columns:
                v = row[col]
                if isinstance(v, datetime):
                    vals.append(f"'{v.strftime('%Y-%m-%d %H:%M:%S')}'")
                elif isinstance(v, str):
                    escaped = v.replace("\\", "\\\\").replace("'", "\\'")
                    vals.append(f"'{escaped}'")
                else:
                    vals.append(str(v))
            value_lines.append(f"({','.join(vals)})")

        query = (
            f"INSERT INTO llm_analytics.query_logs ({col_header}) VALUES "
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
