"""
LangGraph StateGraph that replaces the linear RouterService pipeline.

Flow:
  START → classify → select_model → compress_context → infer
        → quality_check → route_on_quality
            ├─ poor & retry_count < 2 → select_model  (retry loop)
            └─ else → build_response → END
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from typing_extensions import TypedDict

from langgraph.graph import END, StateGraph

from src.models.classification import ClassificationResult
from src.models.requests import QueryRequest, UserTier
from src.models.responses import QueryResponse
from src.services.classifiers.classifier import MultiStageClassifier
from src.services.inference.context_compressor import ContextCompressor
from src.services.inference.inference_engine import InferenceEngine
from src.services.inference.providers.base import InferenceRequest, InferenceResponse
from src.services.analytics.quality_assurance import QualityAssurance
from src.services.selector.selector import ModelSelector, SelectionContext
from src.utils.metrics import get_tracer, REQUEST_DURATION, COST_CENTS_TOTAL, QUALITY_SCORE

logger = logging.getLogger(__name__)
tracer = get_tracer(__name__)


# ---------------------------------------------------------------------------
# State schema
# ---------------------------------------------------------------------------

class RouterState(TypedDict, total=False):
    # Input fields
    query: str
    user_id: str
    user_tier: str
    context: Optional[str]
    max_tokens: int
    temperature: float
    # Pipeline state
    classification: Optional[ClassificationResult]
    selected_model: Optional[str]
    model_score: Optional[float]
    inference_response: Optional[InferenceResponse]
    quality_assessment: Optional[dict]
    response: Optional[QueryResponse]
    retry_count: int
    error: Optional[str]
    start_time: float


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------

def build_router_graph(
    classifier: MultiStageClassifier,
    selector: ModelSelector,
    compressor: ContextCompressor,
    inference_engine: InferenceEngine,
    quality_assurance: QualityAssurance,
) -> StateGraph:
    """Build and compile the LangGraph StateGraph for query routing."""

    # -- Node functions -----------------------------------------------------

    async def classify(state: RouterState) -> dict:
        with tracer.start_as_current_span("classify") as span:
            result = await classifier.classify(state["query"])
            span.set_attribute("query_type", result.query_type.value)
            span.set_attribute("confidence", result.confidence)
            logger.debug("Classified as %s (confidence=%.2f)", result.query_type, result.confidence)

            if result.confidence < 0.5:
                logger.warning(
                    "Low classification confidence (%.2f) — would interrupt for human review",
                    result.confidence,
                )

            return {"classification": result}

    async def select_model(state: RouterState) -> dict:
        with tracer.start_as_current_span("select_model") as span:
            classification: ClassificationResult = state["classification"]
            user_tier_str = state.get("user_tier", "free")
            user_tier = UserTier(user_tier_str)

            context = SelectionContext(
                query_type=classification.query_type,
                user_tier=user_tier,
                confidence=classification.confidence,
                estimated_tokens=len(state["query"].split()) * 2,
                max_latency_ms=None,
                priority="normal",
            )
            choice = await selector.select_model(context)
            span.set_attribute("model", choice.model)
            span.set_attribute("score", choice.score)
            logger.debug("Selected model: %s (score=%.3f)", choice.model, choice.score)
            return {"selected_model": choice.model, "model_score": choice.score}

    async def compress_context(state: RouterState) -> dict:
        with tracer.start_as_current_span("compress_context") as span:
            ctx = state.get("context")
            if ctx and len(ctx) > 10_000:
                compressed = await compressor.compress(ctx)
                span.set_attribute("compressed", True)
                return {"context": compressed}
            span.set_attribute("compressed", False)
            return {}

    async def infer(state: RouterState) -> dict:
        with tracer.start_as_current_span("infer") as span:
            request = InferenceRequest(
                query=state["query"],
                model_name=state["selected_model"],
                max_tokens=state.get("max_tokens", 1000),
                temperature=state.get("temperature", 0.7),
                context=state.get("context"),
                user_id=state.get("user_id", ""),
            )
            response = await inference_engine.process_request(request)
            span.set_attribute("model", response.model_name)
            span.set_attribute("tokens_in", response.input_tokens)
            span.set_attribute("tokens_out", response.output_tokens)
            span.set_attribute("latency_ms", response.latency_ms)
            return {"inference_response": response}

    async def quality_check(state: RouterState) -> dict:
        with tracer.start_as_current_span("quality_check") as span:
            assessment = await quality_assurance.assess_quality(
                query=state["query"],
                response=state["inference_response"],
            )
            span.set_attribute("quality_level", assessment["quality_level"])
            span.set_attribute("composite_score", assessment["composite_score"])
            logger.debug(
                "Quality: %s (score=%.2f)",
                assessment["quality_level"],
                assessment["composite_score"],
            )
            QUALITY_SCORE.labels(model=state["selected_model"]).observe(
                assessment["composite_score"]
            )
            return {"quality_assessment": assessment}

    def route_on_quality(state: RouterState) -> str:
        assessment = state.get("quality_assessment", {})
        retry_count = state.get("retry_count", 0)

        if assessment.get("quality_level") == "poor" and retry_count < 2:
            logger.info("Quality poor — retrying (attempt %d)", retry_count + 1)
            return "retry"
        return "accept"

    async def increment_retry(state: RouterState) -> dict:
        return {"retry_count": state.get("retry_count", 0) + 1}

    async def build_response(state: RouterState) -> dict:
        with tracer.start_as_current_span("build_response"):
            inf: InferenceResponse = state["inference_response"]
            start = state.get("start_time", time.time())
            total_ms = int((time.time() - start) * 1000)

            classification = state.get("classification")
            query_type = classification.query_type.value if classification else ""

            response = QueryResponse(
                response_text=inf.response_text,
                model_used=inf.model_name,
                query_type=query_type,
                processing_time_ms=total_ms,
                cost_cents=inf.cost_cents,
                cached=inf.cached,
            )

            user_tier = state.get("user_tier", "free")
            REQUEST_DURATION.labels(
                model=inf.model_name, tier=user_tier, query_type=query_type,
            ).observe(total_ms / 1000.0)
            COST_CENTS_TOTAL.labels(
                model=inf.model_name, tier=user_tier,
            ).inc(inf.cost_cents)

            return {"response": response}

    # -- Assemble graph -----------------------------------------------------

    graph = StateGraph(RouterState)

    graph.add_node("classify", classify)
    graph.add_node("select_model", select_model)
    graph.add_node("compress_context", compress_context)
    graph.add_node("infer", infer)
    graph.add_node("quality_check", quality_check)
    graph.add_node("increment_retry", increment_retry)
    graph.add_node("build_response", build_response)

    graph.set_entry_point("classify")
    graph.add_edge("classify", "select_model")
    graph.add_edge("select_model", "compress_context")
    graph.add_edge("compress_context", "infer")
    graph.add_edge("infer", "quality_check")

    graph.add_conditional_edges(
        "quality_check",
        route_on_quality,
        {
            "retry": "increment_retry",
            "accept": "build_response",
        },
    )

    graph.add_edge("increment_retry", "select_model")
    graph.add_edge("build_response", END)

    return graph.compile()
