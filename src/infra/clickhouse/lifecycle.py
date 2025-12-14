# from datetime import datetime, timedelta


# class DataLifecycleManager:
#     def __init__(self, clickhouse_client):
#         self.client = clickhouse_client

#     async def archive_old_data(self, days_threshold: int = 30):
#         """Archive data older than threshold to cold storage."""
#         archive_date = datetime.now() - timedelta(days=days_threshold)

#         # Move to archive table
#         await self.client.execute(
#             """
#             INSERT INTO llm_analytics.query_logs_archive
#             SELECT *
#             FROM llm_analytics.query_logs
#             WHERE timestamp < %(archive_date)s
#             """,
#             {"archive_date": archive_date},
#         )

#         # Delete from hot storage
#         await self.client.execute(
#             """
#             ALTER TABLE llm_analytics.query_logs
#             DELETE WHERE timestamp < %(archive_date)s
#             """,
#             {"archive_date": archive_date},
#         )

#     async def optimize_tables(self):
#         """Optimize table storage and indexes."""
#         tables = [
#             "llm_analytics.query_logs",
#             "llm_analytics.hourly_model_stats",
#             "llm_analytics.daily_user_stats",
#         ]

#         for table in tables:
#             await self.client.execute(f"OPTIMIZE TABLE {table} FINAL")
