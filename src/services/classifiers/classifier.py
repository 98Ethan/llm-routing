"""
Query Types and Characteristics

- Code Generation: Function creation, algorithm implementation, debugging
  * Patterns: "write function", "implement algorithm", "fix code"
  * High specificity requirements, accuracy critical
- Data Analysis: Statistical analysis, visualization, insights extraction
  * Patterns: "analyze data", "create chart", "find patterns"
  * Moderate complexity, performance-focused models preferred
- Creative Writing: Content creation, storytelling, marketing copy
  * Patterns: "write story", "create content", "brainstorm ideas"
  * Quality over speed, creative models preferred
- Question Answering: Information retrieval, explanations, definitions
  * Patterns: "what is", "explain", "how does"
  * Broad knowledge requirements, factual accuracy important
"""

from .ensemble import EnsembleClassifier
from .pattern_based import PatternBasedClassifier
from .semantic import SemanticClassifier
from src.models.classification import ClassificationResult


class MultiStageClassifier:
    def __init__(self, config: dict):
        self.config = config
        self.pattern_classifier = PatternBasedClassifier()
        self.semantic_classifier = SemanticClassifier()
        self.ensemble = EnsembleClassifier()

    async def classify(self, query: str) -> ClassificationResult:
        # Stage 1: Pattern matching
        pattern_result = await self.pattern_classifier.classify(query)
        if pattern_result.confidence > 0.85:
            # High confidence, early exit
            return pattern_result

        # Stage 2: Semantic analysis
        semantic_result = await self.semantic_classifier.classify(query)

        # Stage 3: Ensemble decision
        return await self.ensemble.combine(pattern_result, semantic_result)

    # TODO: add classify_batch and caching