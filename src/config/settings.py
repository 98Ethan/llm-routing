from typing import List, Optional

from pydantic import BaseSettings, Field


class Settings(BaseSettings):
    # Application settings
    app_name: str = "LLM Router Platform"
    app_version: str = "1.0.0"
    debug: bool = Field(default=False, env="DEBUG")

    # API Configuration
    api_host: str = Field(default="0.0.0.0", env="API_HOST")
    api_port: int = Field(default=8080, env="API_PORT")

    # Database Configuration
    database_url: str = Field(..., env="DATABASE_URL")
    clickhouse_url: str = Field(..., env="CLICKHOUSE_URL")
    redis_url: str = Field(..., env="REDIS_URL")

    # Kafka Configuration
    kafka_bootstrap_servers: List[str] = Field(
        default=["localhost:9092"], env="KAFKA_BOOTSTRAP_SERVERS"
    )

    # Provider API Keys
    openai_api_key: Optional[str] = Field(None, env="OPENAI_API_KEY")
    anthropic_api_key: Optional[str] = Field(None, env="ANTHROPIC_API_KEY")

    # Model Configuration
    default_model: str = Field(default="gpt-3.5-turbo", env="DEFAULT_MODEL")
    max_tokens_default: int = Field(default=1000, env="MAX_TOKENS_DEFAULT")

    class Config:
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()
