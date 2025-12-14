-- Daily user analytics
CREATE MATERIALIZED VIEW llm_analytics.daily_user_stats
ENGINE = ReplacingMergeTree()
ORDER BY (date, user_id)
POPULATE
AS
SELECT
    toDate(timestamp) AS date,
    user_id,
    user_tier,
    organization,
    count() AS daily_queries,
    sum(cost_cents) AS daily_cost,
    avg(total_processing_time_ms) AS avg_latency,
    countIf(success = 1) * 100.0 / count() AS success_rate,
    arrayStringConcat(groupUniqArray(selected_model), ',') AS models_used
FROM llm_analytics.query_logs
GROUP BY
    date,
    user_id,
    user_tier,
    organization;
