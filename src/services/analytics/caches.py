from dataclasses import dataclass
from typing import Optional
from src.services.models import model_registry


@dataclass
class UserProfile:
    tier: str
    organization: str
    timezone: str


@dataclass
class ModelInfo:
    provider: str
    cost_per_token: float
    capabilities: list


class UserProfileCache:
    """Cache for user profile data."""
    
    async def get(self, user_id: str) -> UserProfile:
        # TODO: Implement actual user profile lookup from database
        return UserProfile(
            tier="free",
            organization="unknown", 
            timezone="UTC"
        )


class ModelMetadataCache:
    """Cache for model metadata using ModelRegistry."""
    
    async def get(self, model_name: str) -> Optional[ModelInfo]:
        all_models = model_registry.get_all_models()
        model_config = all_models.get(model_name)
        
        if model_config:
            return ModelInfo(
                provider=model_config.provider,
                cost_per_token=model_config.cost_per_input_token,
                capabilities=model_config.capabilities
            )
        return None