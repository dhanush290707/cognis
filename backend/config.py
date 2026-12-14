"""Environment-backed application configuration for Cognis.

Owned by: Member 4 — Backend.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")
    use_mock_data: bool = Field(default=True, alias="USE_MOCK_DATA")
    database_path: str = Field(default="./cognis.db", alias="DATABASE_PATH")
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    # NVIDIA OpenAI-compatible API settings (optional during startup)
    nvidia_api_key: str = Field(default="", alias="NVIDIA_API_KEY")
    nvidia_base_url: str = Field(
        default="https://integrate.api.nvidia.com/v1", alias="NVIDIA_BASE_URL"
    )
    nvidia_model: str = Field(default="", alias="NVIDIA_MODEL")

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def nvidia_configured(self) -> bool:
        """Return True when an NVIDIA API key is present."""
        return bool(self.nvidia_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    """Return cached application Settings instance."""
    return Settings()
