from dataclasses import dataclass
from typing import Dict, List, Optional
from src.utils.config_loader import load_config


@dataclass
class ModelConfig:
    name: str
    provider: str
    cost_per_input_token: float  # dollars per token
    cost_per_output_token: float  # dollars per token
    max_context: int
    capabilities: List[str]


class ModelRegistry:
    """Centralized registry for model configurations."""
    
    def __init__(self):
        self._models: Dict[str, ModelConfig] = {}
        self._load_models()
    
    def _load_models(self):
        """Load model configurations from config file."""
        config = load_config()
        models_config = config.get("inference", {}).get("models", {})
        
        for model_name, model_info in models_config.items():
            self._models[model_name] = ModelConfig(
                name=model_name,
                provider=model_info["provider"],
                cost_per_input_token=model_info["cost_per_input_token"],
                cost_per_output_token=model_info["cost_per_output_token"],
                max_context=model_info["max_context"],
                capabilities=model_info["capabilities"]
            )
    
    # def get_model(self, model_name: str) -> Optional[ModelConfig]:
    #     """Get model configuration by name."""
    #     return self._models.get(model_name)
    
    # def get_models_by_provider(self, provider: str) -> List[ModelConfig]:
    #     """Get all models for a specific provider."""
    #     return [model for model in self._models.values() if model.provider == provider]
    
    def get_all_models(self) -> Dict[str, ModelConfig]:
        """Get all model configurations."""
        return self._models.copy()
    
    # def get_cost_info(self, model_name: str) -> Optional[Dict[str, float]]:
    #     """Get cost information for a model (for provider compatibility)."""
    #     model = self.get_model(model_name)
    #     if model:
    #         return {
    #             'input': model.cost_per_input_token,
    #             'output': model.cost_per_output_token
    #         }
    #     return None


# Global instance
model_registry = ModelRegistry()