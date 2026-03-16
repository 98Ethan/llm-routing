CREATE TABLE IF NOT EXISTS llm_analytics.realtime_metrics (
    window_start DateTime,
    window_end DateTime,
    selected_model LowCardinality(String),

    query_count UInt64,
    avg_latency Float32,
    p95_latency Float32 DEFAULT 0,
    p99_latency Float32 DEFAULT 0,
    total_cost UInt64,
    success_rate Float32,
    error_count UInt64 DEFAULT 0,
    unique_users UInt64 DEFAULT 0
)
ENGINE = ReplacingMergeTree()
ORDER BY (window_start, window_end, selected_model)
TTL window_start + INTERVAL 7 DAY;
