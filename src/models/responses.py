from pydantic import BaseModel

class QueryResponse(BaseModel):
    response_text: str
    model_used: str
    query_type: str = ""
    processing_time_ms: int
    cost_cents: float
    cached: bool = False