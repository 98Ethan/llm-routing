import logging
import time
import uuid
from typing import Dict, Optional
from openai import AsyncOpenAI

from src.models.requests import QueryRequest
from src.models.responses import QueryResponse
from src.services.classifiers.classifier import MultiStageClassifier
from src.services.inference.inference_engine import InferenceEngine
from src.services.inference.context_compressor import ContextCompressor
from src.services.inference.providers.base import InferenceRequest
from src.services.analytics.quality_assurance import QualityAssurance
from src.services.analytics.performance_tracker import PerformanceTracker
from src.services.selector.selector import ModelSelector, SelectionContext
from src.services.graph import build_router_graph
from src.services.pipelines.producer import HighThroughputProducer
from src.services.pipelines.events import QueryEvent
from src.utils.config_loader import load_config
from src.config.settings import settings

logger = logging.getLogger(__name__)


class RouterService:
    def __init__(self):
        self.config = load_config()
        self.classifier = MultiStageClassifier(self.config)
        
        # Initialize shared dependencies
        self.performance_tracker = PerformanceTracker()
        
        # Initialize compressor with OpenAI client
        openai_client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.compressor = ContextCompressor(openai_client, model="gpt-4o-mini")
        
        # Inject dependencies
        self.inference_engine = InferenceEngine(
            self.config, 
            self.performance_tracker,
            self.compressor
        )
        self.model_selector = ModelSelector(self.config, self.performance_tracker)
        self.quality_assurance = QualityAssurance()

        # Build LangGraph pipeline
        self.graph = build_router_graph(
            classifier=self.classifier,
            selector=self.model_selector,
            compressor=self.compressor,
            inference_engine=self.inference_engine,
            quality_assurance=self.quality_assurance,
        )

        # Kafka producer (fire-and-forget event publishing) — created in initialize()
        self.producer: Optional[HighThroughputProducer] = None

    async def initialize(self):
        """Initialize the router service."""
        logger.info("RouterService initializing...")
        try:
            self.producer = HighThroughputProducer(
                bootstrap_servers=settings.kafka_bootstrap_servers,
            )
            await self.producer.start()
        except Exception:
            logger.warning("Kafka producer start failed — event publishing disabled", exc_info=True)
            self.producer = None
        logger.info("RouterService initialized successfully")

    async def cleanup(self):
        """Cleanup resources."""
        logger.info("RouterService shutting down...")
        if self.producer:
            try:
                await self.producer.stop()
            except Exception:
                logger.warning("Kafka producer stop failed")
        
    async def process_query(self, request: QueryRequest) -> QueryResponse:
        """Process a user query through the LangGraph pipeline."""
        start_time = time.time()

        try:
            # Build initial state and invoke the graph
            initial_state = {
                "query": request.query,
                "user_id": request.user_id,
                "user_tier": request.user_tier.value,
                "context": request.context,
                "max_tokens": request.max_tokens or 1000,
                "temperature": request.temperature or 0.7,
                "retry_count": 0,
                "start_time": start_time,
            }

            result = await self.graph.ainvoke(initial_state)
            response: QueryResponse = result["response"]

            selected_model = result.get("selected_model", "unknown")
            classification = result.get("classification")
            query_type = classification.query_type.value if classification else "unknown"
            total_time_ms = int((time.time() - start_time) * 1000)

            logger.info("Query processed successfully in %dms using %s", total_time_ms, selected_model)

            # Publish event (fire-and-forget)
            await self._publish_event(
                request=request,
                selected_model=selected_model,
                query_type=query_type,
                processing_time_ms=total_time_ms,
                cost_cents=response.cost_cents,
                success=True,
            )

            return response

        except Exception as e:
            logger.error("Error processing query: %s", e)
            total_time_ms = int((time.time() - start_time) * 1000)
            await self._publish_event(
                request=request,
                selected_model="unknown",
                query_type="unknown",
                processing_time_ms=total_time_ms,
                cost_cents=0,
                success=False,
                error_code=type(e).__name__,
            )
            raise
    
    
    async def _publish_event(
        self,
        request: QueryRequest,
        selected_model: str,
        query_type: str,
        processing_time_ms: int,
        cost_cents: int,
        success: bool,
        error_code: Optional[str] = None,
    ) -> None:
        if not self.producer:
            return
        try:
            event = QueryEvent(
                query_id=uuid.uuid4().hex,
                timestamp=int(time.time() * 1000),
                user_id=request.user_id,
                query_text=request.query,
                query_type=query_type,
                context_length=len(request.context) if request.context else 0,
                selected_model=selected_model,
                routing_reasoning="multi-stage classifier + weighted selector",
                processing_time_ms=processing_time_ms,
                cost_cents=cost_cents,
                success=success,
                error_code=error_code,
            )
            await self.producer.publish_query_event(event)
        except Exception:
            logger.warning("Failed to publish query event to Kafka", exc_info=True)

    def get_performance_summary(self, model_name: str, window: str = "medium") -> Dict:
        """Get performance summary for a model."""
        return self.inference_engine.get_performance_summary(model_name, window)