CREATE TABLE llm_analytics.query_logs (
    query_id String,
    timestamp DateTime64(3) DEFAULT now64(),
    user_id LowCardinality(String),
    user_tier Enum8('free' = 1, 'premium' = 2, 'enterprise' = 3),
    organization LowCardinality(String),

    -- Query characteristics
    query_text String CODEC(ZSTD),
    query_type LowCardinality(String),
    query_length UInt16,
    context_length UInt32,

    -- Model selection
    selected_model LowCardinality(String),
    model_provider LowCardinality(String),
    routing_confidence Float32,
    routing_reasoning String CODEC(ZSTD),

    -- Performance metrics
    classification_time_ms UInt16,
    routing_time_ms UInt16,
    inference_time_ms UInt32,
    total_processing_time_ms UInt32,

    -- Token usage
    tokens_input UInt32,
    tokens_output UInt32,
    tokens_total UInt32 GENERATED ALWAYS AS tokens_input + tokens_output,

    -- Cost analysis
    cost_cents UInt32,
    cost_per_token Float32,

    -- Quality and success
    success UInt8,
    error_code LowCardinality(String),
    error_message String CODEC(ZSTD),
    user_satisfaction_score Float32,

    -- Context
    cached_response UInt8,
    context_compressed UInt8,
    compression_ratio Float32,

    -- Temporal
    hour_of_day UInt8 GENERATED ALWAYS AS toHour(timestamp),
    day_of_week UInt8 GENERATED ALWAYS AS toDayOfWeek(timestamp),

    INDEX idx_user_id user_id TYPE bloom_filter GRANULARITY 1,
    INDEX idx_model selected_model TYPE bloom_filter GRANULARITY 1,
    INDEX idx_query_type query_type TYPE bloom_filter GRANULARITY 1
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, user_id, query_id)
TTL timestamp + INTERVAL 90 DAY
SETTINGS
    index_granularity = 8192,
    index_granularity_bytes = 10485760;