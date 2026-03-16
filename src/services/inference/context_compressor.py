"""Context compressor using Bedrock (nova-micro) for cheap summarization."""

import aioboto3
from src.config.settings import settings


class ContextCompressor:
    def __init__(self, model: str = "amazon.nova-micro-v1:0"):
        self.model = model
        self._session = aioboto3.Session(
            region_name=getattr(settings, "aws_region", "us-east-1"),
            profile_name=getattr(settings, "aws_profile", None),
        )
        self._client = None
        self._client_ctx = None

    async def _ensure_client(self):
        if self._client is None:
            self._client_ctx = self._session.client("bedrock-runtime")
            self._client = await self._client_ctx.__aenter__()
        return self._client

    async def compress(self, context: str) -> str:
        client = await self._ensure_client()

        system_msg = (
            "You compress long conversation history. "
            "Preserve all important facts, entities, user preferences, "
            "and decisions that might be relevant to ANY future question. "
            "Keep the summary concise but complete. Do NOT drop details "
            "just because they are not relevant to the current query."
        )

        response = await client.converse(
            modelId=self.model,
            system=[{"text": system_msg}],
            messages=[
                {"role": "user", "content": [{"text": f"Conversation history:\n{context}"}]},
            ],
            inferenceConfig={"temperature": 0.0, "maxTokens": 512},
        )
        return response["output"]["message"]["content"][0]["text"]

    async def close(self):
        if self._client_ctx is not None:
            await self._client_ctx.__aexit__(None, None, None)
            self._client = None
            self._client_ctx = None
