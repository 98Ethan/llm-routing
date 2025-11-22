-- Optimized query for model comparison dashboard
SELECT
    selected_model,
    quantile(0.5)(total_processing_time_ms) AS median_latency,
    quantile(0.95)(total_processing_time_ms) AS p95_latency,
    quantile(0.99)(total_processing_time_ms) AS p99_latency,
    avg(cost_per_token) AS avg_cost_per_token,
    sum(cost_cents) / 100.0 AS total_cost_usd,
    countIf(success = 1) * 100.0 / count() AS success_rate,
    count() AS total_queries
FROM llm_analytics.query_logs
WHERE timestamp >= now() - INTERVAL 24 HOUR
  AND timestamp < now()
GROUP BY selected_model
ORDER BY total_queries DESC
SETTINGS max_threads = 4;
