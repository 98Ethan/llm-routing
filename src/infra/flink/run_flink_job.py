"""
Entrypoint to submit the LLM analytics Flink job.

Usage (local):
    python -m src.infra.flink.run_flink_job

Usage (Flink cluster):
    flink run -py src/infra/flink/run_flink_job.py
"""

from __future__ import annotations

import argparse
import logging

from src.infra.flink.flink_job import LLMAnalyticsJob

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description="LLM Analytics Flink Job")
    parser.add_argument(
        "--parallelism", type=int, default=2, help="Job parallelism (default: 2)"
    )
    parser.add_argument(
        "--bootstrap-servers", default="kafka:29092",
        help="Kafka bootstrap servers (default: kafka:29092, use localhost:9092 for local)"
    )
    args = parser.parse_args()

    logger.info("Starting LLM Analytics Flink job (parallelism=%d, kafka=%s)", args.parallelism, args.bootstrap_servers)
    job = LLMAnalyticsJob(parallelism=args.parallelism, bootstrap_servers=args.bootstrap_servers)
    job.run()
    logger.info("Flink job submitted")


if __name__ == "__main__":
    main()
