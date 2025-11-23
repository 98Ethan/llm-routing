"""Shared corpora for classifier training and heuristics."""

from typing import Dict, List

from src.models.classification import QueryType

PATTERN_DEFINITIONS: Dict[QueryType, List[str]] = {
    QueryType.CODE_GENERATION: [
        r"\b(write|create|generate)\s+(function|class|code)",
        r"\b(python|javascript|java)\s+(code|script)",
        r"def\s+\w+|class\s+\w+|function\s+\w+",
        r"\b(implement|debug|fix)\s+.{0,30}\b(algorithm|code)",
    ],
    QueryType.DATA_ANALYSIS: [
        r"\b(analyze|analysis)\s+.{0,30}\b(data|dataset)",
        r"\b(plot|chart|graph|visualize)",
        r"\b(pandas|numpy|statistics)",
        r"\b(correlation|regression|trends)",
    ],
    QueryType.CREATIVE_WRITING: [
        r"\b(write|create)\s+.{0,20}\b(story|poem|article)",
        r"\b(creative|fiction|marketing|content)",
        r"\b(brainstorm|ideas)\s+for",
    ],
}

EXAMPLE_SENTENCES: Dict[QueryType, List[str]] = {
    QueryType.CODE_GENERATION: [
        "write a python function to sort data",
        "implement binary search algorithm",
        "create REST API endpoint",
    ],
    QueryType.DATA_ANALYSIS: [
        "analyze sales trends in dataset",
        "create visualization of metrics",
        "find correlations in data",
    ],
    QueryType.CREATIVE_WRITING: [
        "write a short story about space exploration",
        "brainstorm marketing ideas for a new product",
        "create a poem about technology",
    ],
}


__all__ = ["PATTERN_DEFINITIONS", "EXAMPLE_SENTENCES"]
