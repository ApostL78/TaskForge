import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.db.session import get_session
from app.main import app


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


class TestWebhookCreateJob:
    @pytest.mark.anyio
    @patch("app.api.webhook.execute_on_host")
    @patch("app.api.webhook.job_service")
    async def test_create_new_job_201(self, mock_service, mock_celery, client):
        job_id = uuid.uuid4()
        exec_id = uuid.uuid4()
        mock_service.create_job = AsyncMock(return_value=(job_id, True, [exec_id]))

        async with client:
            resp = await client.post("/webhook/jobs", json={
                "external_id": "deploy-42",
                "command_type": "DEPLOY",
                "host_ids": [str(uuid.uuid4())],
                "payload": {"version": "2.1.0"},
            })

        assert resp.status_code == 201
        assert resp.json()["job_id"] == str(job_id)
        mock_celery.delay.assert_called_once_with(str(exec_id))

    @pytest.mark.anyio
    @patch("app.api.webhook.execute_on_host")
    @patch("app.api.webhook.job_service")
    async def test_duplicate_job_200(self, mock_service, mock_celery, client):
        job_id = uuid.uuid4()
        mock_service.create_job = AsyncMock(return_value=(job_id, False, []))

        async with client:
            resp = await client.post("/webhook/jobs", json={
                "external_id": "deploy-42",
                "command_type": "DEPLOY",
                "host_ids": [str(uuid.uuid4())],
            })

        assert resp.status_code == 200
        assert resp.json()["job_id"] == str(job_id)
        mock_celery.delay.assert_not_called()

    @pytest.mark.anyio
    @patch("app.api.webhook.execute_on_host")
    @patch("app.api.webhook.job_service")
    async def test_multiple_executions_dispatch(self, mock_service, mock_celery, client):
        job_id = uuid.uuid4()
        exec_ids = [uuid.uuid4() for _ in range(3)]
        mock_service.create_job = AsyncMock(return_value=(job_id, True, exec_ids))

        async with client:
            resp = await client.post("/webhook/jobs", json={
                "external_id": "multi-host",
                "command_type": "PING",
                "host_ids": [str(uuid.uuid4()) for _ in range(3)],
            })

        assert resp.status_code == 201
        assert mock_celery.delay.call_count == 3
        for i, exec_id in enumerate(exec_ids):
            assert mock_celery.delay.call_args_list[i][0][0] == str(exec_id)


class TestWebhookValidation:
    @pytest.mark.anyio
    async def test_validation_error_has_error_field(self, client):
        async with client:
            resp = await client.post("/webhook/jobs", json={})
        assert resp.status_code == 422
        body = resp.json()
        assert body["error"] == "VALIDATION_ERROR"
        assert "message" in body


class TestWebhookErrorPath:
    @pytest.mark.anyio
    @patch("app.api.webhook.execute_on_host")
    @patch("app.api.webhook.job_service")
    async def test_unexpected_exception_returns_500(self, mock_service, mock_celery, client):
        mock_service.create_job = AsyncMock(side_effect=RuntimeError("db connection lost"))

        async with client:
            resp = await client.post("/webhook/jobs", json={
                "external_id": "crash-test",
                "command_type": "PING",
                "host_ids": [str(uuid.uuid4())],
            })

        assert resp.status_code == 500
        body = resp.json()
        assert body["error"] == "INTERNAL_ERROR"
        assert body["message"] == "Internal server error"
        assert "db connection" not in body["message"]
        mock_celery.delay.assert_not_called()


class TestDispatchAfterCommit:
    @pytest.mark.anyio
    async def test_dispatch_called_after_commit(self):
        call_order = []

        class _OrderTrackingSession:
            def begin(self):
                return self

            async def __aenter__(self):
                call_order.append("begin_enter")
                return self

            async def __aexit__(self, *args):
                call_order.append("begin_exit")

        job_id = uuid.uuid4()
        exec_id = uuid.uuid4()

        with patch("app.api.webhook.job_service") as mock_service, \
             patch("app.api.webhook.execute_on_host") as mock_celery:

            mock_service.create_job = AsyncMock(return_value=(job_id, True, [exec_id]))

            def track_delay(*args):
                call_order.append("delay")

            mock_celery.delay = MagicMock(side_effect=track_delay)

            tracking_session = _OrderTrackingSession()
            app.dependency_overrides[get_session] = _override_session(tracking_session)

            try:
                async with AsyncClient(
                    transport=ASGITransport(app=app), base_url="http://test"
                ) as client:
                    resp = await client.post("/webhook/jobs", json={
                        "external_id": "order-test",
                        "command_type": "DEPLOY",
                        "host_ids": [str(uuid.uuid4())],
                    })

                assert resp.status_code == 201
                assert call_order == ["begin_enter", "begin_exit", "delay"]
            finally:
                app.dependency_overrides.clear()
