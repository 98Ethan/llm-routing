from sentence_transformers import SentenceTransformer, util

from .corpus import EXAMPLE_SENTENCES
from src.models.classification import ClassificationResult, QueryType


class SemanticClassifier:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model = SentenceTransformer(model_name)
        self.reference_embeddings = self._precompute_embeddings()

    @staticmethod
    def _precompute_embeddings(self):
        """Pre-compute embeddings for reference examples"""
        embeddings = {}
        for query_type, example_list in EXAMPLE_SENTENCES.items():
            embeddings[query_type] = self.model.encode(
                example_list, convert_to_tensor=True
            )
        return embeddings

    async def classify(self, query: str) -> ClassificationResult:
        query_embedding = self.model.encode(query, convert_to_tensor=True)
        best_similarity = 0.0
        best_type = QueryType.GENERAL_CHAT

        for query_type, ref_embeddings in self.reference_embeddings.items():
            similarities = util.cos_sim(query_embedding, ref_embeddings).squeeze(0)
            max_sim = float(similarities.max().item())
            if max_sim > best_similarity:
                best_similarity = max_sim
                best_type = query_type

        confidence = min(0.9, max(0.3, best_similarity))
        return ClassificationResult(
            query_type=best_type,
            confidence=confidence,
            method_used="semantic",
        )
