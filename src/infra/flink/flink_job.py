from __future__ import annotations

from pathlib import Path

from pyflink.common import Configuration
from pyflink.datastream import StreamExecutionEnvironment
from pyflink.datastream.functions import ProcessFunction
from pyflink.table import StreamTableEnvironment

from src.services.pipelines.kafka_config import METRICS_TOPIC, QUERY_TOPIC

# Connector JARs directory (relative to project root)
_JAR_DIR = Path(__file__).resolve().parents[2] / "infra" / "flink" / "jars"


class LLMAnalyticsJob:
    def __init__(self, parallelism: int = 4, bootstrap_servers: str = "kafka:29092"):
        self._bootstrap_servers = bootstrap_servers
        config = self._build_jar_config()
        self.env = StreamExecutionEnvironment.get_execution_environment(config)
        self.env.set_parallelism(parallelism)
        self.table_env = StreamTableEnvironment.create(self.env)
        self.table_env.get_config().set(
            "table.exec.source.idle-timeout", "30s"
        )

    @staticmethod
    def _build_jar_config() -> Configuration:
        """Build Configuration with connector JARs (flink-sql-connector-kafka, flink-sql-avro)."""
        jar_files = list(_JAR_DIR.glob("*.jar"))
        if not jar_files:
            raise FileNotFoundError(
                f"No connector JARs found in {_JAR_DIR}. "
                "Run src/infra/flink/download_connectors.sh first."
            )
        jar_urls = ";".join(f"file://{jar.resolve()}" for jar in jar_files)
        config = Configuration()
        config.set_string("pipeline.jars", jar_urls)
        return config

    def setup_sources(self):
        self.table_env.execute_sql(
            f"""
            CREATE TABLE query_events (
                query_id STRING NOT NULL,
                `timestamp` TIMESTAMP(3) NOT NULL,
                user_id STRING NOT NULL,
                query_text STRING NOT NULL,
                query_type STRING NOT NULL,
                context_length INT NOT NULL,
                selected_model STRING NOT NULL,
                routing_reasoning STRING NOT NULL,
                processing_time_ms INT NOT NULL,
                cost_cents FLOAT NOT NULL,
                success BOOLEAN NOT NULL,
                error_code STRING,
                WATERMARK FOR `timestamp` AS `timestamp` - INTERVAL '5' SECOND
            ) WITH (
                'connector' = 'kafka',
                'topic' = '{QUERY_TOPIC}',
                'properties.bootstrap.servers' = '{self._bootstrap_servers}',
                'properties.group.id' = 'flink-analytics',
                'scan.startup.mode' = 'earliest-offset',
                'format' = 'avro'
            )
            """
        )

    def setup_sinks(self):
        self.table_env.execute_sql(
            f"""
            CREATE TABLE aggregated_metrics (
                window_start TIMESTAMP(3) NOT NULL,
                window_end TIMESTAMP(3) NOT NULL,
                selected_model STRING NOT NULL,
                query_count BIGINT NOT NULL,
                avg_latency FLOAT NOT NULL,
                total_cost BIGINT NOT NULL,
                success_rate FLOAT NOT NULL
            ) WITH (
                'connector' = 'kafka',
                'topic' = '{METRICS_TOPIC}',
                'properties.bootstrap.servers' = '{self._bootstrap_servers}',
                'format' = 'json'
            )
            """
        )

    def real_time_aggregations(self):
        self._job_result = self.table_env.execute_sql(
            """
            INSERT INTO aggregated_metrics
            SELECT
                window_start,
                window_end,
                selected_model,
                COUNT(*) AS query_count,
                CAST(AVG(processing_time_ms) AS FLOAT) AS avg_latency,
                SUM(cost_cents) AS total_cost,
                CAST(SUM(CASE WHEN success THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS FLOAT) AS success_rate
            FROM TABLE(
                TUMBLE(TABLE query_events, DESCRIPTOR(`timestamp`), INTERVAL '1' MINUTE)
            )
            GROUP BY window_start, window_end, selected_model
            """
        )

    def run(self):
        """Run the full analytics pipeline: sources → sinks → aggregations."""
        self.setup_sources()
        self.setup_sinks()
        self.real_time_aggregations()
        self._job_result.wait()


class LatencyAnomalyDetector(ProcessFunction):
    def __init__(self, alert_threshold: float = 2.0):
        self.latency_baseline = {}
        self.alert_threshold = alert_threshold

    def process_element(self, value, ctx, out):
        model = value["selected_model"]
        latency = value["processing_time_ms"]

        # Update baseline (exponential moving average)
        if model in self.latency_baseline:
            self.latency_baseline[model] = (
                0.9 * self.latency_baseline[model] + 0.1 * latency
            )
        else:
            self.latency_baseline[model] = latency

        # Check for anomaly
        if latency > self.latency_baseline[model] * self.alert_threshold:
            alert = {
                "alert_type": "latency_spike",
                "model": model,
                "observed_latency": latency,
                "baseline_latency": self.latency_baseline[model],
                "timestamp": ctx.timestamp(),
            }
            out.collect(alert)
