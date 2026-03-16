import time
from anthropic import AsyncAnthropic
from src.services.inference.providers.base import BaseProvider, InferenceRequest, InferenceResponse

class AnthropicProvider(BaseProvider):
    def __init__(self, config: dict):
        self.client = AsyncAnthropic(api_key=config['api_key'])
        self.model_costs = {
            'claude-opus-4-6': {'input': 0.000015, 'output': 0.000075},
            'claude-sonnet-4-6': {'input': 0.000003, 'output': 0.000015},
            'claude-haiku-4-5': {'input': 0.000001, 'output': 0.000005},
        }

    async def generate_response(self, request: InferenceRequest) -> InferenceResponse:
        prompt = request.query
        if request.context:
            prompt = f"{request.context}\n\nHuman: {request.query}\n\nAssistant :"
        else:
            prompt = f"Human: {request.query}\n\nAssistant:"
        start_time = time.perf_counter()
        message = await self.client.messages.create(
            model=request.model_name,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            messages=[{"role": "user", "content": prompt}],
        )
        latency = (time.perf_counter() - start_time) * 1000
        cost = self._calculate_cost(message.usage, request.model_name)
        return InferenceResponse(
            response_text=message.content[0].text,
            model_name=request.model_name,
            provider="anthropic",
            tokens_used=message.usage.input_tokens + message.usage.output_tokens,
            cost_cents=cost,
            latency_ms=latency,
        )

    def _calculate_cost(self, usage, model_name: str) -> float:
        costs = self.model_costs.get(model_name)
        if not costs:
            return 0.0
        input_tokens = getattr(usage, "input_tokens", 0)
        output_tokens = getattr(usage, "output_tokens", 0)
        input_cost = input_tokens * costs['input']
        output_cost = output_tokens * costs['output']
        return (input_cost + output_cost) * 100
