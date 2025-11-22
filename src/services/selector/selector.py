from ..types import QueryType

CAPABILITY_REQUIREMENTS = {
    QueryType.CODE_GENERATION: {
        "required": ["coding", "reasoning"],
        "preferred": ["debugging", "optimization"],
        "context_length": 8000,
    },
    QueryType.DATA_ANALYSIS: {
        "required": ["analysis", "math"],
        "preferred": ["visualization", "statistics"],
        "context_length": 12000,
    },
    QueryType.CREATIVE_WRITING: {
        "required": ["creative", "language"],
        "preferred": ["storytelling", "style"],
        "context_length": 6000,
    },
}

TIER_COST_MULTIPLIERS = {
    "free": 1.5,  # Very cost sensitive
    "premium": 1.2,  # Moderately cost sensitive
    "enterprise": 0.8,  # Quality over cost
}

class ModelSelector:
    def __init__(self, config: dict):
        self.models = self._load_model_configs(config)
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
            score = await self._calculate_composite_score(model, context)
            scores.append((model, score))

        # Sort by score and return best
        scores.sort(key=lambda x: x[1], reverse=True)
        return ModelChoice(model=scores[0][0], score=scores[0][1])

    async def _calculate_composite_score(self, model, context):
        capability_score = self._score_capability_match(model, context)
        cost_score = self._score_cost_efficiency(model, context)
        performance_score = await self._score_performance(model, context)
        availability_score = await self._score_availability(model)
        quality_score = self._score_quality(model, context.query_type)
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