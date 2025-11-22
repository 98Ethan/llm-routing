-- Pre-aggregated cost analysis for the last 30 days
WITH daily_costs AS (
    SELECT
        organization,
        toDate(timestamp) AS date,
        sum(cost_cents) / 100.0 AS daily_cost,
        count() AS daily_queries
    FROM llm_analytics.query_logs
    WHERE timestamp >= now() - INTERVAL 30 DAY
    GROUP BY organization, date
)
SELECT
    organization,
    sum(daily_cost) AS total_cost_30d,
    avg(daily_cost) AS avg_daily_cost,
    sum(daily_queries) AS total_queries_30d,
    total_cost_30d / total_queries_30d AS cost_per_query
FROM daily_costs
GROUP BY organization
ORDER BY total_cost_30d DESC;
