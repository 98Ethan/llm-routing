from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

class UserTier(str, Enum):
    FREE = "free"
    PREMIUM = "premium"
    ENTERPRISE = "enterprise"

class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=10000)
    user_id: str = Field(..., pattern=r'^[a-zA-Z0-9_-]+$')
    user_tier: UserTier = UserTier.FREE
    context: Optional[str] = None
    max_tokens: Optional[int] = Field(default=1000, ge=1, le=4000) 
    temperature: Optional[float] = Field(default=0.7, ge=0.0, le=2.0)

class FeedbackRequest(BaseModel):
    # below are auto-generated fields based on /v1/feedback endpoint
    pass
    # query_id: str = Field(..., regex=r'^[a-f0-9]{32}$')
    # user_id: str = Field(..., regex=r'^[a-zA-Z0-9_-]+$')
    # model_name: str = Field(..., min_length=1, max_length=100)
    # rating: Optional[int] = Field(default=None, ge=1, le=5)
    # feedback_type: Optional[str] = Field(default=None, max_length=50)
    # tags: Optional[list[str]] = None
    # comment: Optional[str] = Field(default=None, max_length=1000)