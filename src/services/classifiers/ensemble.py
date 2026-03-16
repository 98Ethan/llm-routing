from src.models.classification import ClassificationResult


class EnsembleClassifier:
    """Combines pattern and semantic results with weighted voting."""

    PATTERN_WEIGHT = 0.4
    SEMANTIC_WEIGHT = 0.6

    async def combine(
        self,
        pattern_result: ClassificationResult,
        semantic_result: ClassificationResult,
    ) -> ClassificationResult:
        # If both agree on the type, boost confidence
        if pattern_result.query_type == semantic_result.query_type:
            combined_confidence = (
                pattern_result.confidence * self.PATTERN_WEIGHT
                + semantic_result.confidence * self.SEMANTIC_WEIGHT
            ) * 1.2  # agreement bonus
            return ClassificationResult(
                query_type=pattern_result.query_type,
                confidence=min(0.95, combined_confidence),
                method_used="ensemble",
            )

        # Disagreement: weighted confidence decides
        pattern_score = pattern_result.confidence * self.PATTERN_WEIGHT
        semantic_score = semantic_result.confidence * self.SEMANTIC_WEIGHT

        if pattern_score >= semantic_score:
            winner = pattern_result
        else:
            winner = semantic_result

        return ClassificationResult(
            query_type=winner.query_type,
            confidence=max(pattern_score, semantic_score),
            method_used="ensemble",
        )



class EnsembleClassifier2:
    pass
    # def __init__(self):
    #     self.classifiers = {
    #         'pattern': PatternClassifier(),
    #         'semantic': SemanticClassifier(),
    #         'keyword': KeywordClassifier(),
    #     }
    #     self.weights = {'pattern': 0.4, 'semantic': 0.4, 'keyword': 0.2}
    
    # async def classify_ensemble(self, query: str) -> ClassificationResult:
    #     predictions = {}
    #     # Get predictions from all classifiers
    #     for name, classifier in self.classifiers.items():
    #         try:
    #             result = await classifier.classify(query)
    #             predictions[name] = result
    #         except Exception:
    #             continue  # Skip failed classifiers
    #     return self._combine_predictions(predictions)

    # def _combine_predictions(self, predictions: Dict) -> ClassificationResult:
    #     votes = defaultdict(float)
    #     for classifier_name, result in predictions.items():
    #         weight = self.weights.get(classifier_name, 0.1)
    #         weighted_confidence = result.confidence * weight
    #         votes[result.query_type] += weighted_confidence
    #     winning_type = max(votes.keys(), key=lambda k: votes[k])
    #     final_confidence = votes[winning_type]
    #     return ClassificationResult(
    #         query_type=winning_type,
    #         confidence=min(1.0, final_confidence),
    #         method_used="ensemble",
    #     )