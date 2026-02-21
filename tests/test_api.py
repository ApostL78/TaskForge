import pytest
from httpx import ASGITransport, AsyncClient

from app.exceptions import JobNotFoundError
from app.main import app


@app.get("/test-taskforge-error")
async def _raise_taskforge():
    raise JobNotFoundError("job xyz not found")


@app.get("/test-unhandled-error")
async def _raise_unhandled():
    raise RuntimeError("secret internal details")


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


class TestHealthEndpoint:
    @pytest.mark.anyio
    async def test_health(self, client):
        resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


class TestGlobalExceptionHandlers:
    @pytest.mark.anyio
    async def test_unknown_endpoint_returns_404_json(self, client):
        resp = await client.get("/nonexistent")
        assert resp.status_code == 404
        body = resp.json()
        assert body["error"] == "NOT_FOUND"
        assert "message" in body

    @pytest.mark.anyio
    async def test_taskforge_error_handler(self, client):
        resp = await client.get("/test-taskforge-error")
        assert resp.status_code == 404
        body = resp.json()
        assert body["error"] == "JOB_NOT_FOUND"
        assert body["message"] == "job xyz not found"

    @pytest.mark.anyio
    async def test_unhandled_exception_returns_500_no_stacktrace(self, client):
        resp = await client.get("/test-unhandled-error")
        assert resp.status_code == 500
        body = resp.json()
        assert body["error"] == "INTERNAL_ERROR"
        assert body["message"] == "Internal server error"
        assert "secret" not in body["message"]


STUB_ROUTES = [
    ("POST", "/webhook/jobs"),
    ("GET", "/jobs/some-id"),
    ("GET", "/jobs/some-id/executions"),
    ("POST", "/jobs/some-id/approve"),
    ("POST", "/jobs/some-id/reject"),
    ("PUT", "/hosts/host-1/blocks"),
    ("GET", "/hosts/host-1/blocks"),
    ("DELETE", "/hosts/host-1/blocks/DEPLOY"),
]


class TestStubRoutes:
    @pytest.mark.anyio
    @pytest.mark.parametrize(("method", "path"), STUB_ROUTES)
    async def test_stub_returns_501(self, client, method: str, path: str):
        resp = await client.request(method, path)
        assert resp.status_code == 501
        assert resp.json()["error"] == "NOT_IMPLEMENTED"
