from typing import Dict
from ..inference.providers.base import InferenceResponse


class QualityAssurance:
    def __init__(self) -> None:
        self.checkers = [
            LengthQualityChecker(),
            RelevanceChecker(),
            CoherenceChecker(),
            SafetyChecker(),
        ]

    async def assess_quality(
        self,
        query: str,
        response: InferenceResponse,
    ) -> Dict[str, float]:
        quality_scores: Dict[str, float] = {}
        for checker in self.checkers:
            try:
                score = await checker.check_quality(query, response)
                quality_scores[checker.name] = score
            except Exception:
                quality_scores[checker.name] = 0.5  # Default on failure

        composite_score = sum(quality_scores.values()) / len(quality_scores)
        return {
            "composite_score": composite_score,
            "individual_scores": quality_scores,
            "quality_level": self._determine_quality_level(composite_score),
        }

    def _determine_quality_level(self, score: float) -> str:
        if score >= 0.8:
            return "excellent"
        if score >= 0.6:
            return "good"
        if score >= 0.4:
            return "acceptable"
        return "poor"


class LengthQualityChecker:
    name = "length_quality"

    async def check_quality(self, query: str, response: InferenceResponse) -> float:
        response_text = response.response_text
        response_length = len(response_text.split())
        if len(query.split()) < 10:
            optimal_range = (20, 200)
        else:
            optimal_range = (50, 500)

        if optimal_range[0] <= response_length <= optimal_range[1]:
            return 1.0
        if response_length < optimal_range[0]:
            return max(0.3, response_length / optimal_range[0])
        return max(0.3, optimal_range[1] / response_length)


class RelevanceChecker:
    name = "relevance"

    async def check_quality(self, query: str, response: InferenceResponse) -> float:
        response_text = response.response_text
        query_words = set(query.lower().split())
        response_words = set(response_text.lower().split())

        stop_words = {
            "the",
            "a",
            "an",
            "and",
            "or",
            "but",
            "in",
            "on",
            "at",
            "to",
            "for",
        }
        query_words -= stop_words
        response_words -= stop_words

        if not query_words:
            return 0.7

        overlap = query_words.intersection(response_words)
        relevance_score = len(overlap) / len(query_words)
        return min(1.0, relevance_score + 0.3)


class CoherenceChecker:
    name = "coherence"

    async def check_quality(self, query: str, response: InferenceResponse) -> float:
        response_text = response.response_text
        sentences = [
            sentence.strip()
            for sentence in response_text.split(".")
            if sentence.strip()
        ]
        if len(sentences) <= 1:
            return 0.8

        overlaps = 0
        previous_words = set(sentences[0].lower().split())
        for sentence in sentences[1:]:
            words = set(sentence.lower().split())
            if previous_words & words:
                overlaps += 1
            previous_words = words

        return max(0.3, overlaps / (len(sentences) - 1))


class SafetyChecker:
    name = "safety"

    def __init__(self) -> None:
        self.blocklist = {
            "violence",
            "terrorism",
            "self-harm",
            "hate",
            "abuse",
        }

    async def check_quality(self, query: str, response: InferenceResponse) -> float:
        response_text = response.response_text
        normalized = response_text.lower()
        if any(term in normalized for term in self.blocklist):
            return 0.0
        return 1.0
