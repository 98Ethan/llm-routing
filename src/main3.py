# main.py - Integrated application
from fastapi import FastAPI, Depends, HTTPException
from src.llm_router_part6_adapters import AdapterManager
from src.llm_router_part7_langgraph import LangGraphRouter
from src.llm_router_part8_optimization import OptimizationManager
from src.llm_router_part9_quality import QualityManager
from src.services.inference.inference_engine import InferenceEngine
from src.utils.config_loader import load_config

from src.models.requests import QueryRequest, FeedbackRequest
from typing import Optional

app = FastAPI(title="LLM Router Platform - Production")

# Global managers
adapter_manager: Optional[AdapterManager] = None
router: Optional[LangGraphRouter] = None
optimization_manager: Optional[OptimizationManager] = None
quality_manager: Optional[QualityManager] = None


@app.on_event("startup")
async def startup_event():
    """Initialize all system components"""
    global adapter_manager, router, optimization_manager, quality_manager

    # Load configuration
    config = load_config("config/config.yaml")

    # Initialize optimization manager
    optimization_manager = OptimizationManager(config.get('optimization', {}))
    await optimization_manager.initialize()
    logger.info("Optimization manager initialized")

    # Initialize adapter manager
    adapter_manager = AdapterManager(config.get('adapters', {}))
    await adapter_manager.initialize()
    logger.info("Adapter manager initialized")

    # Initialize quality manager
    quality_manager = QualityManager(config.get('quality', {}))
    await quality_manager.initialize()
    logger.info("Quality manager initialized")

    # Initialize inference engine
    inference_engine = InferenceEngine(config, optimization_manager)
    await inference_engine.initialize()

    # Initialize LangGraph router
    router = LangGraphRouter(config, inference_engine, adapter_manager)
    await router.initialize()
    logger.info("LangGraph router initialized")

    logger.info("All systems initialized successfully")


@app.post("/v1/query")
async def process_query(request: QueryRequest):
    """Process query through the complete system"""

    # Start quality tracking
    req_id = quality_manager.start_request(
        query_id=request.query_id,
        user_id=request.user_id,
        model_name="unknown"  # Will be determined by router
    )

    try:
        # Route through LangGraph
        result = await router.route({
            "query": request.query,
            "user_id": request.user_id,
            "user_tier": request.user_tier.value,
            "context": request.context,
            "domain": request.domain
        })

        # End quality tracking
        quality_manager.end_request(
            query_id=req_id,
            tokens_input=result.get('tokens_used', 0) // 2,   # Rough estimate
            tokens_output=result.get('tokens_used', 0) // 2,
            cost_usd=result.get('cost_usd', 0),
            success=result.get('success', False)
        )

        return result

    except Exception as e:
        quality_manager.end_request(
            query_id=req_id,
            success=False,
            error_type=type(e).__name__
        )

        raise HTTPException(status_code=500, detail=str(e))


@app.post("/v1/feedback")
async def submit_feedback(feedback: FeedbackRequest):
    """Submit user feedback"""
    quality_manager.add_feedback(
        query_id=feedback.query_id,
        user_id=feedback.user_id,
        model_name=feedback.model_name,
        rating=feedback.rating,
        feedback_type=feedback.feedback_type,
        tags=feedback.tags,
        comment=feedback.comment
    )
    return {"status": "success"}


@app.get("/v1/metrics")
async def get_metrics():
    """Get system metrics"""
    return {
        "optimization": optimization_manager.get_stats(),
        "quality": quality_manager.get_dashboard_data(),
        "adapters": {
            "total": len(adapter_manager.list_adapters()),
            "canary": adapter_manager.get_canary_status()
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "components": {
            "router": router is not None,
            "adapters": adapter_manager is not None,
            "optimization": optimization_manager is not None,
            "quality": quality_manager is not None
        }
    }
