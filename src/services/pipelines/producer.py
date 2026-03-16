from __future__ import annotations

import logging
from io import BytesIO
from typing import List, Optional
from zlib import crc32

from aiokafka import AIOKafkaProducer
from fastavro import schemaless_writer

from .events import QueryEvent
from .kafka_config import (
    QUERY_TOPIC,
    load_query_event_schema,
    load_topics_config,
)

logger = logging.getLogger(__name__)


class HighThroughputProducer:
    def __init__(
        self,
        bootstrap_servers: List[str],
        topics_config_path: Optional[str] = None,
        schema_path: Optional[str] = None,
    ):
        self._topics_config = load_topics_config(topics_config_path)
        self._query_topic_metadata = self._topics_config["topics"][QUERY_TOPIC]
        self._parsed_schema = load_query_event_schema(schema_path)
        self._bootstrap_servers = bootstrap_servers

        self.producer = AIOKafkaProducer(
            bootstrap_servers=bootstrap_servers,
            max_batch_size=32768,
            linger_ms=50,
            compression_type='lz4',
            acks=1,
            value_serializer=self._avro_serializer,
            key_serializer=self._key_serializer,
        )

    async def start(self) -> None:
        await self.producer.start()
        logger.info("Kafka producer started (servers=%s)", self._bootstrap_servers)

    async def stop(self) -> None:
        await self.producer.stop()
        logger.info("Kafka producer stopped")

    async def publish_query_event(self, event: QueryEvent) -> None:
        await self.producer.send(
            QUERY_TOPIC,
            key=event.query_id,
            value=event,
        )

    def _avro_serializer(self, event: QueryEvent) -> bytes:
        payload = event.to_dict()
        buffer = BytesIO()
        schemaless_writer(buffer, self._parsed_schema, payload)
        return buffer.getvalue()

    @staticmethod
    def _key_serializer(key: str) -> bytes:
        return key.encode("utf-8")

    def _calculate_partition(self, key: str) -> int:
        partitions = self._query_topic_metadata.get("partitions", 1)
        return crc32(key.encode("utf-8")) % partitions
