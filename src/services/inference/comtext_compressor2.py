from collections import defaultdict
from typing import List, Dict

def _select_compression_method(self, context: str, target_ratio: float) -> CompressionMethod:
    if target_ratio > 0.8:
        return CompressionMethod.TRUNCATION
    elif self._is_structured_content(context):
        return CompressionMethod.EXTRACTIVE
    elif self._is_conversational(context):
        return CompressionMethod.SEMANTIC_GRAPH
    else:
        return CompressionMethod.ATTENTION_BASED

#####################################################

class SentenceScorer:
    def score_sentences(self, sentences: List[str]) -> List[float]:
        scores = []
        word_freq = self._calculate_word_frequency(sentences)
        for i, sentence in enumerate(sentences):
            score = 0
            # Length score (prefer medium-length sentences)
            length = len(sentence.split())
            if 10 <= length <= 30:
                score += 1.0
            elif 5 <= length <= 50:
                score += 0.7
            else:
                score += 0.3
            # Frequency score
            words = sentence.lower().split()
            freq_score = sum(word_freq.get(word, 0) for word in words) / len(words)
            score += min(1.0, freq_score / max(word_freq.values()))
            # Position score (beginning/end important)
            if i < len(sentences) * 0.2 or i >= len(sentences) * 0.8:
                score += 0.5
            # Keyword bonus
            important_keywords = {'important', 'key', 'main', 'conclusion'}
            if any(keyword in sentence.lower() for keyword in important_keywords):
                score += 0.3
            scores.append(score)
        return scores


async def compress_extractive(self, context: str, target_tokens: int) -> str:
    sentences = self._split_sentences(context)
    scores = self.scorer.score_sentences(sentences)
    # Select sentences greedily by score
    selected = []
    current_tokens = 0
    # Sort by score, preserving original indices
    indexed_sentences = [
        (sent, score, i) for i, (sent, score) in enumerate(zip(sentences, scores))
    ]
    indexed_sentences.sort(key=lambda x: x[1], reverse=True)
    for sentence, score, original_index in indexed_sentences:
        sentence_tokens = len(sentence.split())
        if current_tokens + sentence_tokens <= target_tokens:
            selected.append((sentence, original_index))
            current_tokens += sentence_tokens
    # Restore original order
    selected.sort(key=lambda x: x[1])
    return " ".join([sent for sent, _ in selected])

#####################################################

class SemanticGraphCompressor:
    def build_similarity_graph(self, units: List[str]) -> Dict[int, Dict[int, float]]:
        graph = defaultdict(dict)
        # Extract keywords for each unit
        unit_keywords = []
        for unit in units:
            keywords = set(
                word.lower()
                for word in unit.split()
                if len(word) > 3 and word.isalpha()
            )
            unit_keywords.append(keywords)
        # Calculate pairwise similarities
        for i in range(len(units)):
            for j in range(i + 1, len(units)):
                similarity = self._jaccard_similarity(
                    unit_keywords[i], unit_keywords[j]
                )
                if similarity > 0.2:  # Threshold for connection
                    graph[i][j] = similarity
                    graph[j][i] = similarity
        return graph

    def _jaccard_similarity(self, set1: set, set2: set) -> float:
        intersection = set1.intersection(set2)
        union = set1.union(set2)
        return len(intersection) / len(union) if union else 0.0

    # Centrality Calculation
    def calculate_centrality(
        self, graph: Dict[int, Dict[int, float]]
    ) -> Dict[int, float]:
        centrality = {}
        for node in graph:
            # Weighted degree centrality
            total_weight = sum(graph[node].values())
            centrality[node] = total_weight
        # Normalize
        if centrality:
            max_centrality = max(centrality.values())
            for node in centrality:
                centrality[node] /= max_centrality
        return centrality


class CompressionMetrics:
    def record_compression(
        self,
        method: str,
        original_tokens: int,
        compressed_tokens: int,
        quality_score: float,
        processing_time_ms: float,
    ):
        metrics = {
            'compression_ratio': compressed_tokens / original_tokens,
            'quality_score': quality_score,
            'processing_time_ms': processing_time_ms,
            'efficiency': quality_score / (processing_time_ms / 1000),
            'token_savings': original_tokens - compressed_tokens,
        }
        self.history.append(metrics)
        return metrics