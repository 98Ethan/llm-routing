from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional


@dataclass
class QueryEvent:
    """
    Structured representation of the llm.events.QueryEvent Avro schema.
    """

    query_id: str
    timestamp: int  # epoch millis
    user_id: str
    query_text: str
    query_type: str
    context_length: int
    selected_model: str
    routing_reasoning: str
    processing_time_ms: int
    cost_cents: float
    success: bool
    error_code: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)
