from src.models.classification import ClassificationResult


class EnsembleClassifier:
    """Lightweight combiner that picks the higher-confidence result."""
    
    async def combine(
        self,
        pattern_result: ClassificationResult,
        semantic_result: ClassificationResult,
    ) -> ClassificationResult:
        return (
            semantic_result
            if semantic_result.confidence >= pattern_result.confidence
            else pattern_result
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