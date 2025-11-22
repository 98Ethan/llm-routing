from dataclasses import dataclass
from enum import Enum


class QueryType(str, Enum):
    CODE_GENERATION = "code_generation"
    DATA_ANALYSIS = "data_analysis"
    CREATIVE_WRITING = "creative_writing"
    GENERAL_CHAT = "general_chat"


@dataclass(frozen=True)
class ClassificationResult:
    query_type: QueryType
    confidence: float
    method_used: str

__all__ = ["QueryType", "ClassificationResult"]
