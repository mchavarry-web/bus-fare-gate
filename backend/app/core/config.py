"""Core configuration — loads from environment / .env file."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # App
    app_name: str = "Bus Fare Gate API"
    debug: bool = False
    api_prefix: str = "/api/v1"
    secret_key: str = "CHANGE-ME-IN-PRODUCTION"
    access_token_expire_minutes: int = 60 * 24 * 7  # 1 week

    # Postgres — Fly.io injects DATABASE_URL as postgres:// so we fix it at runtime
    database_url: str = "postgresql+asyncpg://bus:bus@localhost:5432/busfaregate"
    database_url_sync: str = "postgresql://bus:bus@localhost:5432/busfaregate"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Fix Fly.io's postgres:// → postgresql+asyncpg://
        if self.database_url.startswith("postgres://"):
            object.__setattr__(self, "database_url",
                self.database_url.replace("postgres://", "postgresql+asyncpg://", 1))
        if self.database_url_sync.startswith("postgres://"):
            object.__setattr__(self, "database_url_sync",
                self.database_url_sync.replace("postgres://", "postgresql://", 1))
        # asyncpg doesn't understand sslmode — strip it
        import re
        url = self.database_url
        url = re.sub(r'[?&]sslmode=[^&]*', '', url)
        # clean up leftover ? or & at end
        url = url.rstrip('?&')
        object.__setattr__(self, "database_url", url)

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Fleet defaults
    default_currency: str = "PEN"
    gate_heartbeat_timeout_seconds: int = 300  # 5 min = offline

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
