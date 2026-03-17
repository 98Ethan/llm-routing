import time
import httpx
from src.services.inference.providers.base import BaseProvider, InferenceRequest, InferenceResponse

class VLLMProvider(BaseProvider):
    def __init__(self, config: dict):
        self.base_url = config['base_url']
        self.client = httpx.AsyncClient(base_url=self.base_url)

    async def generate_response(self, request: InferenceRequest) -> InferenceResponse:
        prompt = request.query
        if request.context:
            prompt = f"{request.context}\n\n{request.query}"
        payload = {
            "model": request.model_name,
            "prompt": prompt,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
        }
        start_time = time.perf_counter()
        response = await self.client.post("/v1/completions", json=payload)
        data = response.json()
        latency = (time.perf_counter() - start_time) * 1000
        usage = data["usage"]
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)
        return InferenceResponse(
            response_text=data["choices"][0]["text"],
            model_name=request.model_name,
            provider="vllm",
            tokens_used=input_tokens + output_tokens,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_cents=0.0,
            latency_ms=latency,
        )

    async def health_check(self) -> bool:
        try:
            response = await self.client.get("/health")
            return response.status_code == 200
        except:
            return False
