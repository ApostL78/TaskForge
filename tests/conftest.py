from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.db.session import get_session
from app.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def settings():
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost/test",
        sync_database_url="postgresql+psycopg2://test:test@localhost/test",
    )


class _FakeSession:
    """Fake async session that simulates transaction context manager."""

    def __init__(self):
        self.execute = AsyncMock()
        self.flush = AsyncMock()

    def begin(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


def _override_session(fake_session):
    async def _get():
        yield fake_session
    return _get


@pytest.fixture
def fake_session():
    return _FakeSession()


@pytest.fixture
def client(fake_session):
    app.dependency_overrides[get_session] = _override_session(fake_session)
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


@pytest.fixture
def override_session():
    """Returns _override_session factory for tests that need custom session overrides."""
    return _override_session


def _configure_settings(mock_settings):
    mock_settings.approval_required_commands = ["DEPLOY"]
    mock_settings.max_retries = 3
    mock_settings.default_timeout_seconds = 300
    mock_settings.batch_size = 500


@pytest.fixture
def configure_settings():
    return _configure_settings
