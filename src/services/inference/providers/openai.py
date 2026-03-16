import time
from openai import AsyncOpenAI
from src.services.inference.providers.base import BaseProvider, InferenceRequest, InferenceResponse

class OpenAIProvider(BaseProvider):
    def __init__(self, config: dict):
        self.client = AsyncOpenAI(api_key=config['api_key'])
        
        # dollars per token
        self.model_costs = {
            'gpt-4.1': {'input': 0.000002, 'output': 0.000008},
            'gpt-4.1-mini': {'input': 0.0000004, 'output': 0.0000016},
            'o3': {'input': 0.000002, 'output': 0.000008},
            'o3-mini': {'input': 0.0000011, 'output': 0.0000044},
        }

    async def generate_response(self, request: InferenceRequest) -> InferenceResponse:
        messages = []
        if request.context:
            messages.append({"role": "system", "content": request.context})
        messages.append({"role": "user", "content": request.query})
        start_time = time.perf_counter()
        response = await self.client.chat.completions.create(
            model=request.model_name,
            messages=messages,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
        )
        latency = (time.perf_counter() - start_time) * 1000
        cost = self._calculate_cost(response.usage, request.model_name)
        return InferenceResponse(
            response_text=response.choices[0].message.content,
            model_name=request.model_name,
            provider="openai",
            tokens_used=response.usage.total_tokens,
            cost_cents=cost,
            latency_ms=latency,
        )

    def _calculate_cost(self, usage, model_name: str) -> float:
        """Calculate cost in cents based on token usage and model pricing."""
        costs = self.model_costs.get(model_name)
        if not costs:
            return 0.0
        # TODO If you use the “Responses API” (newer OpenAI API), the field names may differ
        # (for example input_tokens, output_tokens rather than prompt_tokens, completion_tokens).
        prompt_tokens = getattr(usage, "prompt_tokens", 0)
        completion_tokens = getattr(usage, "completion_tokens", 0)
        input_cost = prompt_tokens * costs['input']
        output_cost = completion_tokens * costs['output']
        return (input_cost + output_cost) * 100
