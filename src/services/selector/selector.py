import math
from src.models.classification import QueryType
from ...models.requests import UserTier
from ..models import ModelConfig, model_registry
from ..analytics.performance_tracker import PerformanceTracker
from dataclasses import dataclass
from typing import Optional, List

@dataclass
class SelectionContext:
    query_type: QueryType
    user_tier: UserTier
    confidence: float = 1.0
    estimated_tokens: int = 100
    max_latency_ms: Optional[int] = None
    priority: str = "normal"

@dataclass
class ModelChoice:
    model: str
    score: float

CAPABILITY_REQUIREMENTS = {
    QueryType.CODE_GENERATION: {
        "required": ["coding"],
        "preferred": ["tool_use", "fast"],
        "context_length": 8000,
    },
    QueryType.DATA_ANALYSIS: {
        "required": ["analysis"],
        "preferred": ["deep_reasoning", "tool_use"],
        "context_length": 12000,
    },
    QueryType.CREATIVE_WRITING: {
        "required": ["creative"],
        "preferred": ["language", "deep_reasoning"],
        "context_length": 6000,
    },
    QueryType.GENERAL_CHAT: {
        "required": [],
        "preferred": ["fast", "cheap"],
        "context_length": 4000,
    },
}

TIER_COST_MULTIPLIERS = {
    "free": 1.5,  # Very cost sensitive
    "premium": 1.2,  # Moderately cost sensitive
    "enterprise": 0.8,  # Quality over cost
}

class ModelSelector:
    def __init__(self, config: dict, performance_tracker: Optional[PerformanceTracker] = None):
        self.config = config
        self.performance_tracker = performance_tracker
        self.weights = {
            "capability": 0.35,
            "cost": 0.25,
            "performance": 0.20,
            "availability": 0.15,
            "quality": 0.05,
        }

    async def select_model(self, context: SelectionContext) -> ModelChoice:
        available_models = await self._get_healthy_models()
        scores = []
        for model in available_models:
            score = self._calculate_composite_score(model, context)
            scores.append((model, score))

        # Sort by score and return best
        scores.sort(key=lambda x: x[1], reverse=True)
        if scores:
            return ModelChoice(model=scores[0][0].name, score=scores[0][1])
        else:
            # Fallback to tiered default based on query type
            return ModelChoice(model=self._get_default_model(context.query_type), score=0.5)
    
    # Maps query types to which tiered default to use
    _QUERY_TYPE_DEFAULTS = {
        QueryType.CODE_GENERATION: "fast",
        QueryType.DATA_ANALYSIS: "reasoning",
        QueryType.CREATIVE_WRITING: "reasoning",
        QueryType.GENERAL_CHAT: "cheap",
    }

    def _get_default_model(self, query_type: QueryType) -> str:
        defaults = self.config.get("inference", {}).get("default_models", {})
        tier = self._QUERY_TYPE_DEFAULTS.get(query_type, "fast")
        fallback = self.config.get("inference", {}).get("default_model", "us.anthropic.claude-sonnet-4-6")
        return defaults.get(tier, fallback)

    async def _get_healthy_models(self) -> List[ModelConfig]:
        """Get all healthy models. For now, assume all models are healthy."""
        all_models = model_registry.get_all_models()
        return list(all_models.values())

    def _calculate_composite_score(self, model: ModelConfig, context: SelectionContext) -> float:
        capability_score = self._score_capability_match(model, context)
        cost_score = self._score_cost_efficiency(model, context)
        performance_score = self._score_performance(model, context)
        availability_score = 1.0
        quality_score = 0.8

        return (
            capability_score * self.weights["capability"]
            + cost_score * self.weights["cost"]
            + performance_score * self.weights["performance"]
            + availability_score * self.weights["availability"]
            + quality_score * self.weights["quality"]
        )

    def _score_capability_match(
        self, model: ModelConfig, context: SelectionContext
    ) -> float:
        requirements = CAPABILITY_REQUIREMENTS.get(context.query_type, {})
        required_caps = set(requirements.get("required", []))
        model_caps = set(model.capabilities)
        # Check required capabilities
        if not required_caps.issubset(model_caps):
            return 0.0  # Missing required capabilities

        # Score based on coverage
        preferred_caps = set(requirements.get("preferred", []))
        if preferred_caps:
            preferred_coverage = len(model_caps & preferred_caps) / len(preferred_caps)
        else:
            preferred_coverage = 1.0

        # Context length check
        required_context = requirements.get("context_length", 4000)
        context_score = 1.0 if model.max_context >= required_context else 0.5
        return 0.7 + (preferred_coverage * 0.2) + (context_score * 0.1)

    def _score_cost_efficiency(self, model: ModelConfig, context: SelectionContext) -> float:
        """Score model based on cost efficiency for the user tier."""
        estimated_cost = self._estimate_query_cost(model, context.estimated_tokens)
        
        # Get tier multiplier (higher multiplier = more cost sensitive)
        tier_str = context.user_tier.value if hasattr(context.user_tier, 'value') else str(context.user_tier).lower()
        cost_multiplier = TIER_COST_MULTIPLIERS.get(tier_str, 1.0)
        
        # Penalize expensive models more for cost-sensitive tiers
        adjusted_cost = estimated_cost * cost_multiplier
        
        # Convert cost to score (lower cost = higher score)
        # Using exponential decay to heavily penalize expensive models
        max_cost = 10.0  # cents, rough maximum we expect
        cost_score = math.exp(-adjusted_cost / max_cost)
        
        return min(1.0, cost_score)

    def _estimate_query_cost(self, model: ModelConfig, estimated_tokens: int) -> float:
        input_tokens = estimated_tokens * 0.7
        output_tokens = estimated_tokens * 0.3
        input_cost = input_tokens * model.cost_per_input_token * 100  # cents
        output_cost = output_tokens * model.cost_per_output_token * 100
        return input_cost + output_cost
    
    def _score_performance(
        self, model: ModelConfig, context: SelectionContext
    ) -> float:
        if not self.performance_tracker:
            return 0.5

        summary = self.performance_tracker.get_performance_summary(model.name, "medium")
        if not summary:
            return 0.5  # Neutral when no data

        success_rate = summary.get("success_rate", 0.5)
        avg_latency_ms = summary.get("avg_latency_ms", 5000)

        # Use tier-specific SLA or config default
        latency_slas = self.config.get("policies", {}).get("latency_slas", {})
        tier_str = context.user_tier.value if hasattr(context.user_tier, "value") else str(context.user_tier).lower()
        latency_sla = context.max_latency_ms or latency_slas.get(tier_str, 10000)

        latency_score = max(0.0, 1.0 - (avg_latency_ms / latency_sla))
        return 0.6 * success_rate + 0.4 * latency_score

