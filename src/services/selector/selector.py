import math
from src.models.classification import QueryType
from ...models.requests import UserTier
from ..models import ModelConfig, model_registry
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
        "preferred": ["storytelling", "language"],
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
    def __init__(self, config: dict):
        self.config = config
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
            # Fallback to default
            default_model = self.config.get("inference", {}).get("default_model", "o3-mini")
            return ModelChoice(model=default_model, score=0.5)
    
    async def _get_healthy_models(self) -> List[ModelConfig]:
        """Get all healthy models. For now, assume all models are healthy."""
        all_models = model_registry.get_all_models()
        return list(all_models.values())

    def _calculate_composite_score(self, model: ModelConfig, context: SelectionContext) -> float:
        capability_score = self._score_capability_match(model, context)
        cost_score = self._score_cost_efficiency(model, context)
        # TODO: Implement these methods later
        # performance_score = await self._score_performance(model, context)
        # availability_score = await self._score_availability(model)
        # quality_score = self._score_quality(model, context.query_type)
        
        # Temporary default scores
        performance_score = 0.8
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
    
    async def _score_performance(
        self, model: ModelConfig, context: SelectionContext
    ) -> float:
        recent_latency = await self.metrics.get_avg_latency(model.name)
        current_load = await self.load_monitor.get_load(model.name)

        # Check hard constraints
        if context.max_latency_ms and recent_latency > context.max_latency_ms:
            return 0.0

        # Score latency (lower is better)
        latency_score = max(0, 1.0 - (recent_latency / 10000))
        # Score current load (lower is better)
        load_score = max(0, 1.0 - (current_load / model.max_concurrent))

        # Weight by priority
        if context.priority == "critical":
            return latency_score * 0.8 + load_score * 0.2
        return latency_score * 0.6 + load_score * 0.4
    





# When multiple models have similar scores, distribute load across them.
async def balance_selection(self, top_models: List[ModelConfig]) -> ModelConfig:
    loads = {}
    for model in top_models:
        loads[model.name] = await self.load_monitor.get_load(model.name)
    # Select the least loaded model among the tied candidates.
    return min(top_models, key=lambda m: loads[m.name])