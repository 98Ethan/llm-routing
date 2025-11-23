from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from src.config.settings import settings
from src.models.requests import QueryRequest
from src.models.responses import QueryResponse
from src.services.router import RouterService

# Dependency injection
router_service = RouterService()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await router_service.initialize()
    yield
    # Shutdown
    await router_service.cleanup()

# Initialize FastAPI app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Enterprise-grade LLM routing platform",
    lifespan=lifespan,
)

# Add middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

async def get_router_service() -> RouterService:
    return router_service


# Routes
@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": settings.app_version}


@app.post("/v1/query", response_model=QueryResponse)
async def process_query(
    request: QueryRequest,
    router: RouterService = Depends(get_router_service),
):
    try:
        response = await router.process_query(request)
        return response
    except Exception as e:  # pragma: no cover - simple passthrough
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
    )
