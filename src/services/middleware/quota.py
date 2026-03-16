import json
import logging
import time
from typing import Optional

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from redis.asyncio import Redis

logger = logging.getLogger(__name__)


class QuotaMiddleware(BaseHTTPMiddleware):
    """Enforces per-user hourly and daily request quotas using Redis counters."""

    def __init__(self, app, redis: Redis, tier_quotas: dict):
        super().__init__(app)
        self.redis = redis
        self.tier_quotas = tier_quotas

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path != "/v1/query" or request.method != "POST":
            return await call_next(request)

        # Read and cache the body so downstream can re-read it
        body_bytes = await request.body()
        try:
            body = json.loads(body_bytes)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return await call_next(request)

        user_id = body.get("user_id")
        user_tier = body.get("user_tier", "free").lower()

        if not user_id:
            return await call_next(request)

        quotas = self.tier_quotas.get(user_tier)
        if not quotas:
            return await call_next(request)

        # Check hourly quota
        hourly_key = f"quota:{user_id}:hourly"
        hourly_limit = quotas.get("hourly", 10)
        hourly_count = await self.redis.get(hourly_key)

        if hourly_count is not None and int(hourly_count) >= hourly_limit:
            return self._quota_exceeded_response(user_tier, hourly_limit, "hourly")

        # Check daily quota
        daily_key = f"quota:{user_id}:daily"
        daily_limit = quotas.get("daily", 100)
        daily_count = await self.redis.get(daily_key)

        if daily_count is not None and int(daily_count) >= daily_limit:
            return self._quota_exceeded_response(user_tier, daily_limit, "daily")

        # Increment counters (fixed-window: only set TTL on first creation)
        pipe = self.redis.pipeline()
        pipe.incr(hourly_key)
        pipe.incr(daily_key)
        await pipe.execute()

        # Set TTL only if not already set (NX-style: fixed window, not sliding)
        await self.redis.expire(hourly_key, 3600, nx=True)
        await self.redis.expire(daily_key, self._seconds_until_midnight(), nx=True)

        return await call_next(request)

    @staticmethod
    def _quota_exceeded_response(tier: str, limit: int, window: str) -> Response:
        return Response(
            content=json.dumps({
                "detail": "Quota exceeded",
                "tier": tier,
                "limit": limit,
                "window": window,
            }),
            status_code=429,
            media_type="application/json",
        )

    @staticmethod
    def _seconds_until_midnight() -> int:
        now = time.time()
        # Seconds remaining in the current UTC day
        seconds_today = int(now) % 86400
        return 86400 - seconds_today
