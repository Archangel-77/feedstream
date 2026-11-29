from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+asyncpg://feedstream:feedstream@localhost:5433/feedstream"
    redis_url: str = "redis://localhost:6379/0"
    # Cache is optional: fail fast and then skip Redis for a cooldown, so an
    # outage degrades to database reads instead of stalling writes.
    redis_socket_timeout_seconds: float = 1.0
    redis_failure_cooldown_seconds: int = 30
    # Empty means "derive from REDIS_URL". Set to "memory://" on single-instance
    # deployments so rate limiting never blocks the event loop on Redis.
    rate_limit_storage_uri: str = ""
    ais_api_key: str = ""
    # The AIS upstream handshake can take 20-30s; the websockets default is 10s.
    ais_open_timeout_seconds: int = 60
    app_env: str = "development"
    log_level: str = "INFO"
    debug_stats_token: str = "local-dev-token"
    enable_metrics: bool = True
    enable_docs: bool = True
    # Free PaaS tiers give you a single process, so the worker and the
    # retention job can optionally run inside the API process instead.
    enable_embedded_worker: bool = False
    enable_embedded_retention: bool = False
    worker_metrics_port: int = 9100
    retention_days: int = 30
    retention_batch_size: int = 5000
    retention_interval_minutes: int = 1440
    public_base_url: str = "http://localhost:8000"
    github_repo_url: str = "https://github.com/Archangel-77/feedstream"


settings = Settings()


def get_settings() -> Settings:
    """Get settings instance."""
    return settings
