import logging
import time
from typing import Dict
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
        self.model_selector = ModelSelector(self.config)
        self.quality_assurance = QualityAssurance()
        
    async def initialize(self):
        """Initialize the router service."""
        logger.info("RouterService initializing...")
        # TODO: Add any async initialization logic here
        logger.info("RouterService initialized successfully")
        
    async def cleanup(self):
        """Cleanup resources."""
        logger.info("RouterService shutting down...")
        # TODO: Add cleanup logic here
        
    async def process_query(self, request: QueryRequest) -> QueryResponse:
        """Process a user query through the complete pipeline."""
        start_time = time.time()
        
        try:
            # Step 1: Classify the query
            classification_result = await self.classifier.classify(request.query)
            logger.debug(f"Query classified as {classification_result.query_type} with confidence {classification_result.confidence}")
            
            # Step 2: Select model using ModelSelector
            context = SelectionContext(
                query_type=classification_result.query_type,
                user_tier=request.user_tier,
                confidence=classification_result.confidence,
                estimated_tokens=len(request.query.split()) * 2,  # Rough estimate
                max_latency_ms=None,  # Could be set based on user tier
                priority="normal"
            )
            model_choice = await self.model_selector.select_model(context)
            selected_model = model_choice.model
            logger.debug(f"Selected model: {selected_model}")
            
            # Step 3: Create inference request
            inference_request = InferenceRequest(
                query=request.query,
                model_name=selected_model,
                max_tokens=request.max_tokens or 1000,
                temperature=request.temperature or 0.7,
                context=request.context,
                user_id=request.user_id
            )
            
            # Step 4: Get response from inference engine
            inference_response = await self.inference_engine.process_request(inference_request)
            
            # Step 5: Assess quality of the response
            quality_assessment = await self.quality_assurance.assess_quality(
                query=request.query,
                response=inference_response
            )
            
            logger.debug(f"Quality assessment: {quality_assessment['quality_level']} (score: {quality_assessment['composite_score']:.2f})")
            
            # Step 6: Build final response
            total_time_ms = int((time.time() - start_time) * 1000)
            
            response = QueryResponse(
                response_text=inference_response.response_text,
                model_used=inference_response.model_name,
                processing_time_ms=total_time_ms,
                cost_cents=int(inference_response.cost_cents),
                cached=inference_response.cached
            )
            
            logger.info(f"Query processed successfully in {total_time_ms}ms using {selected_model}")
            return response
            
        except Exception as e:
            logger.error(f"Error processing query: {e}")
            raise
    
    
    def get_performance_summary(self, model_name: str, window: str = "medium") -> Dict:
        """Get performance summary for a model."""
        return self.inference_engine.get_performance_summary(model_name, window)