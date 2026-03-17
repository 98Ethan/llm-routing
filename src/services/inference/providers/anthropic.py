import time
from anthropic import AsyncAnthropic
from src.services.inference.providers.base import BaseProvider, InferenceRequest, InferenceResponse

class AnthropicProvider(BaseProvider):
    def __init__(self, config: dict):
        self.client = AsyncAnthropic(api_key=config['api_key'])

    async def generate_response(self, request: InferenceRequest) -> InferenceResponse:
        messages = [{"role": "user", "content": request.query}]
        kwargs = {
            "model": request.model_name,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "messages": messages,
        }
        if request.context:
            kwargs["system"] = request.context
        start_time = time.perf_counter()
        message = await self.client.messages.create(**kwargs)
        latency = (time.perf_counter() - start_time) * 1000
        input_tokens = message.usage.input_tokens
        output_tokens = message.usage.output_tokens
        return InferenceResponse(
            response_text=message.content[0].text,
            model_name=request.model_name,
            provider="anthropic",
            tokens_used=input_tokens + output_tokens,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_cents=0.0,
            latency_ms=latency,
        )
