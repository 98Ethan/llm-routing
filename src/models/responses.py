from pydantic import BaseModel

class QueryResponse(BaseModel):
    response_text: str
    model_used: str
    processing_time_ms: int
    cost_cents: int
    cached: bool = False