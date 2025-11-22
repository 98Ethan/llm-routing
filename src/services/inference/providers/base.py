from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

@dataclass
class InferenceRequest:
    query: str
    model_name: str
    max_tokens: int = 1000
    temperature: float = 0.7
    context: Optional[str] = None
    user_id: str = ""


@dataclass
class InferenceResponse:
    response_text: str
    model_name: str
    provider: str
    tokens_used: int
    cost_cents: float
    latency_ms: float
    cached: bool = False


class BaseProvider(ABC):
    @abstractmethod
    async def generate_response(self, request: InferenceRequest) -> InferenceResponse:
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        pass

    @abstractmethod
    def _calculate_cost(self, usage, model_name: str) -> float:
        """Calculate cost in cents based on token usage and model pricing."""
        pass