from __future__ import annotations

from pyflink.datastream import StreamExecutionEnvironment
from pyflink.datastream.functions import ProcessFunction
from pyflink.table import StreamTableEnvironment


class LLMAnalyticsJob:
    def __init__(self, parallelism: int = 4):
        self.env = StreamExecutionEnvironment.get_execution_environment()
        self.env.set_parallelism(parallelism)
        self.table_env = StreamTableEnvironment.create(self.env)

    def setup_sources(self):
        # Kafka source for query events
        self.table_env.execute_sql(
            """
            CREATE TABLE query_events (
                query_id STRING,
                event_time TIMESTAMP(3) METADATA FROM 'timestamp',
                user_id STRING,
                query_text STRING,
                selected_model STRING,
                processing_time_ms INT,
                cost_cents INT,
                success BOOLEAN,
                WATERMARK FOR event_time AS event_time - INTERVAL '5' SECOND
            ) WITH (
                'connector' = 'kafka',
                'topic' = 'llm.queries.raw',
                'properties.bootstrap.servers' = 'kafka:9092',
                'format' = 'avro'
            )
            """
        )

    def real_time_aggregations(self):
        # 1-minute tumbling window aggregations
        result = self.table_env.sql_query(
            """
            SELECT
                TUMBLE_START(event_time, INTERVAL '1' MINUTE) AS window_start,
                selected_model,
                COUNT(*) AS query_count,
                AVG(processing_time_ms) AS avg_latency,
                SUM(cost_cents) AS total_cost,
                SUM(CASE WHEN success THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS success_rate
            FROM query_events
            GROUP BY
                TUMBLE(event_time, INTERVAL '1' MINUTE),
                selected_model
            """
        )

        # Output to ClickHouse for real-time dashboards
        result.execute_insert("realtime_metrics").wait()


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
