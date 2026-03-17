import time
from openai import AsyncOpenAI
from src.services.inference.providers.base import BaseProvider, InferenceRequest, InferenceResponse

class OpenAIProvider(BaseProvider):
    def __init__(self, config: dict):
        self.client = AsyncOpenAI(api_key=config['api_key'])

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
        input_tokens = response.usage.prompt_tokens
        output_tokens = response.usage.completion_tokens
        return InferenceResponse(
            response_text=response.choices[0].message.content,
            model_name=request.model_name,
            provider="openai",
            tokens_used=input_tokens + output_tokens,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_cents=0.0,
            latency_ms=latency,
        )
