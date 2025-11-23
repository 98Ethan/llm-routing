import re
from functools import lru_cache

from .corpus import PATTERN_DEFINITIONS
from src.models.classification import ClassificationResult, QueryType


class PatternBasedClassifier:
    """Simple regex-driven classifier for fast routing."""

    def __init__(self) -> None:
        self._compiled_patterns = self._compile_patterns()

    @staticmethod
    def _compile_patterns():
        return {
            category: [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
            for category, patterns in PATTERN_DEFINITIONS.items()
        }

    @lru_cache(maxsize=5000)
    def _cached_classify(self, query: str) -> ClassificationResult:
        for query_type, patterns in self._compiled_patterns.items():
            for pattern in patterns:
                if pattern.search(query):
                    return ClassificationResult(
                        query_type=query_type,
                        confidence=0.9,
                        method_used="pattern",
                    )
        return ClassificationResult(
            query_type=QueryType.GENERAL_CHAT,
            confidence=0.2,
            method_used="pattern",
        )

    async def classify(self, query: str) -> ClassificationResult:
        return self._cached_classify(query)
