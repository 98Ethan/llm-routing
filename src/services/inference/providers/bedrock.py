import logging
import time
from typing import Optional

import aioboto3
from src.services.inference.providers.base import BaseProvider, InferenceRequest, InferenceResponse

logger = logging.getLogger(__name__)


class BedrockProvider(BaseProvider):
    """AWS Bedrock provider using the async Converse API via aioboto3."""

    def __init__(self, config: dict):
        self._region = config.get("aws_region", "us-east-1")
        self._profile = config.get("aws_profile")

        self._session = aioboto3.Session(
            region_name=self._region,
            profile_name=self._profile,
        )
        # Lazy-initialized async client (created on first call)
        self._client = None
        self._client_ctx = None


    async def _ensure_client(self):
        """Lazily create the async bedrock-runtime client."""
        if self._client is None:
            self._client_ctx = self._session.client("bedrock-runtime")
            self._client = await self._client_ctx.__aenter__()
        return self._client

    async def generate_response(self, request: InferenceRequest) -> InferenceResponse:
        client = await self._ensure_client()

        messages = [{"role": "user", "content": [{"text": request.query}]}]

        kwargs: dict = {
            "modelId": request.model_name,
            "messages": messages,
            "inferenceConfig": {
                "temperature": request.temperature,
                "maxTokens": request.max_tokens,
            },
        }
        if request.context:
            kwargs["system"] = [{"text": request.context}]

        start_time = time.perf_counter()
        response = await client.converse(**kwargs)
        latency = (time.perf_counter() - start_time) * 1000

        output_text = response["output"]["message"]["content"][0]["text"]
        usage = response.get("usage", {})
        input_tokens = usage.get("inputTokens", 0)
        output_tokens = usage.get("outputTokens", 0)

        return InferenceResponse(
            response_text=output_text,
            model_name=request.model_name,
            provider="bedrock",
            tokens_used=input_tokens + output_tokens,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_cents=0.0,
            latency_ms=latency,
        )

    async def health_check(self) -> bool:
        try:
            client = await self._ensure_client()
            await client.converse(
                modelId="amazon.nova-micro-v1:0",
                messages=[{"role": "user", "content": [{"text": "ping"}]}],
                inferenceConfig={"maxTokens": 1},
            )
            return True
        except Exception:
            logger.warning("Bedrock health check failed", exc_info=True)
            return False

    async def close(self) -> None:
        """Close the underlying aiohttp session."""
        if self._client_ctx is not None:
            await self._client_ctx.__aexit__(None, None, None)
            self._client = None
            self._client_ctx = None
