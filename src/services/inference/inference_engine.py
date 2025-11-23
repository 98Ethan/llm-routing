import time
import logging
from typing import Dict, Optional

from src.services.inference.providers.base import BaseProvider, InferenceRequest, InferenceResponse
from src.services.inference.providers.openai import OpenAIProvider
from src.services.inference.providers.anthropic import AnthropicProvider
from src.services.inference.providers.vllm import VLLMProvider
from src.services.inference.context_compressor import ContextCompressor
from src.services.analytics.performance_tracker import PerformanceTracker
from src.services.models import model_registry

from src.config.settings import settings

logger = logging.getLogger(__name__)

class InferenceEngine:
    def __init__(
        self, 
        config: dict, 
        performance_tracker: PerformanceTracker,
        compressor: ContextCompressor
    ):
        self.providers = self._initialize_providers(config)
        # self.cache = ResponseCache() # TODO: Implement caching mechanism
        self.performance_tracker = performance_tracker
        self.compressor = compressor # TODO: maybe have a default compressor

    def _initialize_providers(self, config: dict) -> Dict[str, BaseProvider]:
        """Initialize providers based on models from ModelRegistry."""
        
        provider_classes = {
            "openai": OpenAIProvider,
            "anthropic": AnthropicProvider,
            "vllm": VLLMProvider,
        }
        
        # Get unique providers needed from model registry
        all_models = model_registry.get_all_models()
        required_providers = {model.provider for model in all_models.values()}
        
        provider_instances: Dict[str, BaseProvider] = {}
        
        # Initialize each required provider
        for provider_name in required_providers:
            if provider_name not in provider_classes:
                logger.error(f"Unknown provider '{provider_name}' required by models")
                continue
                
            # Get API key from settings
            api_key = getattr(settings, f"{provider_name}_api_key", None)
            if not api_key:
                logger.error(f"Missing API key for provider '{provider_name}'")
                continue
                
            # Initialize provider
            provider_cls = provider_classes[provider_name]
            provider_instances[provider_name] = provider_cls({"api_key": api_key})
            logger.info(f"Initialized provider: {provider_name}")
        
        # Build model-to-provider mapping
        self.model_provider_map = {
            model_name: model.provider 
            for model_name, model in all_models.items()
        }
        
        self.default_model = config.get("inference", {}).get("default_model", "o3-mini")
        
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

        start_time = time.time()
        response = None

        try:
            # Route to appropriate provider
            provider = self._get_provider(request.model_name)
            response = await provider.generate_response(request)
            
            # TODO: Cache response
            # if self._should_cache(request, response):
            #     await self.cache.set(cache_key, response)
            return response
            
        finally:
            # Always record performance metrics, whether success or failure
            if response:
                # Successful request - use actual response data
                await self.performance_tracker.record_inference(
                    model_name=response.model_name,
                    latency_ms=response.latency_ms,
                    cost_cents=response.cost_cents,
                    success=True,
                    quality_score=1.0  # TODO: Will be updated when QualityAssurance is integrated
                )
            else:
                # Failed request - use request data and calculated latency
                latency_ms = (time.time() - start_time) * 1000
                await self.performance_tracker.record_inference(
                    model_name=request.model_name,
                    latency_ms=latency_ms,
                    cost_cents=0.0,  # No cost for failed requests
                    success=False,
                    quality_score=0.0  # Failed requests have zero quality
                )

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

    def get_performance_summary(self, model_name: str, window: str = "medium"):
        """Get performance summary for a specific model."""
        return self.performance_tracker.get_performance_summary(model_name, window)
