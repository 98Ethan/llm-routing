-- Hourly model performance metrics
CREATE MATERIALIZED VIEW llm_analytics.hourly_model_stats
ENGINE = SummingMergeTree()
ORDER BY (hour, model, user_tier)
POPULATE
AS
SELECT
    toStartOfHour(timestamp) AS hour,
    selected_model AS model,
    user_tier,
    count() AS query_count,
    sum(total_processing_time_ms) AS total_latency,
    sum(cost_cents) AS total_cost,
    sum(tokens_total) AS total_tokens,
    countIf(success = 1) AS success_count,
    countIf(cached_response = 1) AS cache_hits,
    uniq(user_id) AS unique_users
FROM llm_analytics.query_logs
GROUP BY
    hour,
    model,
    user_tier;