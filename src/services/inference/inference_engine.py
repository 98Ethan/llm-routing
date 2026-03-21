import time
import logging
from typing import Dict, Optional

from src.services.inference.providers.base import BaseProvider, InferenceRequest, InferenceResponse
from src.services.inference.providers.openai import OpenAIProvider
from src.services.inference.providers.anthropic import AnthropicProvider
from src.services.inference.providers.vllm import VLLMProvider
from src.services.inference.providers.bedrock import BedrockProvider
from src.services.inference.context_compressor import ContextCompressor
from src.services.inference.circuit_breaker import CircuitBreakerRegistry, CircuitBreakerOpenError
from src.services.analytics.performance_tracker import PerformanceTracker
from src.services.models import model_registry

from src.config.settings import settings
from src.utils.metrics import TOKENS_TOTAL

logger = logging.getLogger(__name__)

class InferenceEngine:
    def __init__(
        self,
        config: dict,
        performance_tracker: PerformanceTracker,
        compressor: ContextCompressor
    ):
        self.providers = self._initialize_providers(config)
        self.performance_tracker = performance_tracker
        self.compressor = compressor

        # Initialize circuit breakers from config
        cb_config = config.get("policies", {}).get("circuit_breaker", {})
        self.circuit_breakers = CircuitBreakerRegistry(
            failure_threshold=cb_config.get("failure_threshold", 5),
            recovery_timeout=cb_config.get("half_open_after", 30),
        )

    def _initialize_providers(self, config: dict) -> Dict[str, BaseProvider]:
        """Initialize providers based on models from ModelRegistry."""
        
        provider_classes = {
            "openai": OpenAIProvider,
            "anthropic": AnthropicProvider,
            "vllm": VLLMProvider,
            "bedrock": BedrockProvider,
        }

        # Providers that authenticate via IAM/session rather than an API key
        iam_providers = {"bedrock"}

        # Get unique providers needed from model registry
        all_models = model_registry.get_all_models()
        required_providers = {model.provider for model in all_models.values()}

        provider_instances: Dict[str, BaseProvider] = {}

        # Initialize each required provider
        for provider_name in required_providers:
            if provider_name not in provider_classes:
                logger.error(f"Unknown provider '{provider_name}' required by models")
                continue

            if provider_name in iam_providers:
                # IAM-based providers use boto3 session credentials
                provider_config = {
                    "aws_region": getattr(settings, "aws_region", "us-east-2"),
                    "aws_profile": getattr(settings, "aws_profile", None),
                }
            else:
                # API-key-based providers
                api_key = getattr(settings, f"{provider_name}_api_key", None)
                if not api_key:
                    logger.error(f"Missing API key for provider '{provider_name}'")
                    continue
                provider_config = {"api_key": api_key}

            provider_cls = provider_classes[provider_name]
            provider_instances[provider_name] = provider_cls(provider_config)
            logger.info(f"Initialized provider: {provider_name}")
        
        # Build model-to-provider mapping
        self.model_provider_map = {
            model_name: model.provider 
            for model_name, model in all_models.items()
        }
        
        self.default_model = config.get("inference", {}).get("default_model", "us.anthropic.claude-sonnet-4-6")
        
        return provider_instances

    async def process_request(self, request: InferenceRequest) -> InferenceResponse:
        # Compress context if needed
        if request.context and len(request.context) > 10000:
            request.context = await self.compressor.compress(request.context)

        # Check circuit breaker before calling provider
        provider_name = self.model_provider_map.get(request.model_name)
        if provider_name:
            if not self.circuit_breakers.allow_request(provider_name):
                breaker = self.circuit_breakers.get(provider_name)
                raise CircuitBreakerOpenError(provider_name, breaker.retry_after)

        start_time = time.time()
        response = None

        try:
            provider = self._get_provider(request.model_name)
            response = await provider.generate_response(request)

            # Calculate cost centrally from ModelRegistry (single source of truth)
            response.cost_cents = self._calculate_cost(
                request.model_name, response.input_tokens, response.output_tokens
            )

            TOKENS_TOTAL.labels(direction="input", model=request.model_name).inc(response.input_tokens)
            TOKENS_TOTAL.labels(direction="output", model=request.model_name).inc(response.output_tokens)

            # Record success on circuit breaker
            if provider_name:
                self.circuit_breakers.record_success(provider_name)

            return response

        except CircuitBreakerOpenError:
            raise
        except Exception:
            # Record failure on circuit breaker
            if provider_name:
                self.circuit_breakers.record_failure(provider_name)
            raise

        finally:
            if response:
                await self.performance_tracker.record_inference(
                    model_name=response.model_name,
                    latency_ms=response.latency_ms,
                    cost_cents=response.cost_cents,
                    success=True,
                    quality_score=1.0,
                )
            else:
                latency_ms = (time.time() - start_time) * 1000
                await self.performance_tracker.record_inference(
                    model_name=request.model_name,
                    latency_ms=latency_ms,
                    cost_cents=0.0,
                    success=False,
                    quality_score=0.0,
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

    @staticmethod
    def _calculate_cost(model_name: str, input_tokens: int, output_tokens: int) -> float:
        """Calculate cost in cents using ModelRegistry pricing (single source of truth)."""
        all_models = model_registry.get_all_models()
        model = all_models.get(model_name)
        if not model:
            return 0.0
        input_cost = input_tokens * model.cost_per_input_token
        output_cost = output_tokens * model.cost_per_output_token
        return (input_cost + output_cost) * 100  # dollars to cents

    def get_performance_summary(self, model_name: str, window: str = "medium"):
        """Get performance summary for a specific model."""
        return self.performance_tracker.get_performance_summary(model_name, window)
