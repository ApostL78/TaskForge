import pytest


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def settings():
    """Isolated Settings instance for testing (no env file side effects)."""
    from app.config import Settings

    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost/test",
        sync_database_url="postgresql+psycopg2://test:test@localhost/test",
    )
