"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Agentic Platform Service."""

    app_name: str = "Agentic Platform Service"
    app_env: str = "development"
    log_level: str = "INFO"
    default_tool_timeout_seconds: float = 5.0
    max_workflow_steps: int = 10
    max_concurrent_workflow_steps: int = 3
    rate_limit_requests: int = 60
    rate_limit_window_seconds: float = 60.0
    agent_hmac_secret: str = "dev-local-hmac-secret-change-in-prod"
    mcp_default_scopes: list[str] = [
        "tools:read",
        "data:analyze",
        "data:transform",
        "research:search",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
