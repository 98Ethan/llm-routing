import logging
from typing import Dict

from src.services.inference.providers.base import BaseProvider, InferenceRequest, InferenceResponse
from src.services.inference.providers.openai import OpenAIProvider
from src.services.inference.providers.anthropic import AnthropicProvider
from src.services.inference.providers.vllm import VLLMProvider
from src.services.inference.context_compressor import ContextCompressor

from src.config.settings import settings

logger = logging.getLogger(__name__)

class InferenceEngine:
    def __init__(self, config: dict):
        self.providers = self._initialize_providers(config)
        # self.cache = ResponseCache() # TODO: Implement caching mechanism
        self.compressor = ContextCompressor()

    def _initialize_providers(self, config: dict) -> Dict[str, BaseProvider]:
        """Instantiate providers defined under the inference section."""

        provider_registry = {
            "openai": OpenAIProvider,
            "anthropic": AnthropicProvider,
            "vllm": VLLMProvider,
        }

        inference_cfg = config.get("inference", {})
        provider_cfgs = inference_cfg.get("providers", [])

        provider_instances: Dict[str, BaseProvider] = {}
        model_provider_map: Dict[str, str] = {}

        for provider_cfg in provider_cfgs:
            provider_name = provider_cfg.get("name", "")
            provider_cls = provider_registry.get(provider_name)
            if not provider_cls:
                logger.warning("Unknown provider '%s' in configuration", provider_name)
                continue

            # Retrieve API key from settings based on provider name
            provider_key = f"{provider_name}_api_key"
            api_key = getattr(settings, provider_key, None)
            if not api_key:
                raise RuntimeError(f"Missing {provider_key} for provider {provider_name}")

            # Instantiate provider
            instance_config = dict(provider_cfg.get("config") or {})
            instance_config.setdefault("api_key", api_key)
            instance = provider_cls(instance_config)
            provider_instances[provider_name] = instance

            for model_name in provider_cfg.get("models", []):
                model_provider_map[model_name] = provider_name

        self.model_provider_map = model_provider_map
        self.default_model = inference_cfg.get("default_model")

        return provider_instances

    async def process_request(self, request: InferenceRequest) -> InferenceResponse:
        # TODO: Check cache first
        # cache_key = self._generate_cache_key(request)
        # cached = await self.cache.get(cache_key)
        # if cached:
        #     return cached

        # Compress context if needed
        if request.context and len(request.context) > 10000:
            request.context = await self.compressor.compress(request.context) #TODO

        # Route to appropriate provider
        provider = self._get_provider(request.model_name)
        response = await provider.generate_response(request)

        # TODO: Cache response
        # if self._should_cache(request, response):
        #     await self.cache.set(cache_key, response)
        return response

    def _get_provider(self, model_name: str) -> BaseProvider:
        """Return provider instance for a given model, falling back to defaults."""

        resolved_model = model_name or self.default_model
        if not resolved_model:
            raise ValueError("No model specified and no default model configured.")

        provider_name = self.model_provider_map.get(resolved_model)
        if not provider_name:
            raise ValueError(f"Model '{resolved_model}' is not configured for any provider.")

        provider = self.providers.get(provider_name)
        if not provider:
            raise ValueError(f"Provider '{provider_name}' not initialized.")

        return provider
