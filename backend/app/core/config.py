"""Configuration from environment variables using pydantic-settings."""
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Core
    secret_key: str = Field(min_length=32, description="JWT secret key")
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    max_offline_hours: int = 48
    environment: str = "development"

    # Database
    database_url: str = Field(description="PostgreSQL connection string")

    # Redis (optional)
    redis_url: str | None = None  # e.g. redis://localhost:6379/0

    # Feature flags
    enable_leaderboard: bool = True
    enable_friends: bool = True
    enable_offline_production: bool = True
    enable_missions: bool = True
    enable_achievements: bool = True

    # CORS
    cors_origins: list[str] | None = None  # e.g. ["http://localhost:3000"]

    @property
    def is_dev(self) -> bool:
        return self.environment == "development"


settings = Settings()
