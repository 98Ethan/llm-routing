-- Migration: Update retention TTL and add cold storage archive


-- 1. Detailed logs retention: 90 days
ALTER TABLE llm_analytics.query_logs
    MODIFY TTL timestamp + INTERVAL 90 DAY;


-- 2. Hourly aggregations retention: 1 year
ALTER TABLE llm_analytics.hourly_model_stats
    MODIFY TTL hour + INTERVAL 365 DAY;


-- 3. Daily aggregations retention: 2 years
ALTER TABLE llm_analytics.daily_user_stats
    MODIFY TTL date + INTERVAL 730 DAY;


-- -- 4. Archive old data to object storage
-- CREATE TABLE llm_analytics.query_logs_archive (
--     /* same columns as llm_analytics.query_logs */
-- )
ENGINE = MergeTree()
ORDER BY (timestamp, user_id)
SETTINGS storage_policy = 's3_cold_storage';
