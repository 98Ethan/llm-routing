-- Daily user analytics
-- Uses SummingMergeTree (not ReplacingMergeTree) because the MV only sees
-- newly inserted rows per batch, not the full table. Replacing would discard
-- earlier partial aggregates; Summing accumulates them correctly.
-- Non-additive metrics (avg latency, success rate) are derived at query time:
--   avg_latency  = total_latency / daily_queries
--   success_rate = success_count * 100.0 / daily_queries
CREATE MATERIALIZED VIEW llm_analytics.daily_user_stats
ENGINE = SummingMergeTree()
ORDER BY (date, user_id, user_tier, organization)
POPULATE
AS
SELECT
    toDate(timestamp) AS date,
    user_id,
    user_tier,
    organization,
    count() AS daily_queries,
    sum(cost_cents) AS daily_cost,
    sum(total_processing_time_ms) AS total_latency,
    countIf(success = 1) AS success_count
FROM llm_analytics.query_logs
GROUP BY
    date,
    user_id,
    user_tier,
    organization;
