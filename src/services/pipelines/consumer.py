import asyncio
import json
from typing import List, Tuple

from aiokafka import AIOKafkaConsumer

from src.services.pipelines.data_enrich import DataEnrichmentProcessor


class ScalableConsumerGroup:
    def __init__(
        self,
        group_id: str,
        topic: str,
        enricher: DataEnrichmentProcessor
    ):
        self.group_id = group_id
        self.topic = topic
        self.consumers: List[Tuple[AIOKafkaConsumer, asyncio.Task]] = []
        self.enricher = enricher

    async def start_consumers(self, num_consumers: int):
        for i in range(num_consumers):
            consumer = AIOKafkaConsumer(
                self.topic,
                bootstrap_servers=["kafka:9092"],
                group_id=self.group_id,
                auto_offset_reset="latest",
                enable_auto_commit=False,  # Manual commit for reliability
                max_poll_records=100,
                fetch_min_bytes=1024,
                fetch_max_wait_ms=500,
            )

            # Start consumer task
            task = asyncio.create_task(self._consumer_loop(consumer, i))
            self.consumers.append((consumer, task))

    async def _consumer_loop(self, consumer: AIOKafkaConsumer, consumer_id: int):
        await consumer.start()

        try:
            async for message in consumer:
                await self._process_message(message, consumer_id)
                await consumer.commit()
        except Exception as e:
            logger.error(f"Consumer {consumer_id} error: {e}")
        finally:
            await consumer.stop()

    async def _process_message(self, message, consumer_id: int):
        # Process message with error handling
        try:
            event = json.loads(message.value)
            enriched = await self.enrich_event(event)
            await self.send_to_clickhouse(enriched)
        except Exception as e:
            # Send to dead letter queue
            await self.send_to_dlq(message, str(e))

    async def enrich_event(self, event: dict) -> dict:
        return await self.enrichment_processor.enrich_query_event(event)
