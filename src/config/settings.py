from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings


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

    # AWS Bedrock (uses IAM credentials, no API key needed)
    aws_region: str = Field(default="us-east-1", env="AWS_REGION")
    aws_profile: Optional[str] = Field(None, env="AWS_PROFILE")

    # Model Configuration
    default_model: str = Field(default="us.anthropic.claude-sonnet-4-6", env="DEFAULT_MODEL")
    max_tokens_default: int = Field(default=1000, env="MAX_TOKENS_DEFAULT")

    # OpenTelemetry
    otel_exporter_otlp_endpoint: Optional[str] = Field(None, env="OTEL_EXPORTER_OTLP_ENDPOINT")

    # LangSmith tracing
    langsmith_api_key: Optional[str] = Field(None, env="LANGSMITH_API_KEY")
    langsmith_project: str = Field(default="llm-routing", env="LANGSMITH_PROJECT")
    langsmith_tracing: bool = Field(default=False, env="LANGSMITH_TRACING")

    class Config:
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()
