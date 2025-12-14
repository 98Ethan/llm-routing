CREATE TABLE llm_analytics.realtime_metrics (
    window_start DateTime,
    selected_model LowCardinality(String),

    query_count UInt64,
    avg_latency Float32,
    p95_latency Float32,
    p99_latency Float32,
    total_cost UInt64,
    success_rate Float32,
    error_count UInt64,
    unique_users UInt64
)
ENGINE = SummingMergeTree()
ORDER BY (window_start, selected_model)
TTL window_start + INTERVAL 7 DAY;
