from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://postgres:postgres@db:5432/taskforge"
    sync_database_url: str = "postgresql+psycopg2://postgres:postgres@db:5432/taskforge"
    redis_url: str = "redis://redis:6379/0"
    agent_url: str = "http://agent:8001"
    max_retries: int = 3
    default_timeout_seconds: int = 300
    batch_size: int = 500
    api_pool_size: int = 10
    api_max_overflow: int = 20
    worker_pool_size: int = 5
    worker_max_overflow: int = 10
    pool_recycle: int = 3600
    connect_timeout: int = 10
    error_rate_threshold: float = 0.5
    approval_required_commands: list[str] = ["DEPLOY"]

    model_config = {
        "env_prefix": "TASKFORGE_",
        "env_file": ".env",
        "case_sensitive": False,
    }


settings = Settings()
