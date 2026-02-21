import time
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient

import agent.main
from agent.main import AgentSettings, app


@pytest.fixture
def agent_env():
    """Configure agent with zero latency for fast tests."""
    original = agent.main.settings
    agent.main.settings = AgentSettings(
        success_rate=0.8,
        error_rate=0.1,
        timeout_rate=0.1,
        latency_min=0,
        latency_max=0,
    )
    yield
    agent.main.settings = original


@pytest.fixture
async def agent_client(agent_env):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


class TestAgentHealth:
    @pytest.mark.anyio
    async def test_health(self, agent_client):
        resp = await agent_client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


class TestAgentExecuteEndpoint:
    @pytest.mark.anyio
    async def test_execute_accepts_valid_payload(self, agent_client):
        payload = {
            "execution_id": "test-uuid-123",
            "command_type": "DEPLOY",
            "payload": {"key": "value"},
        }
        resp = await agent_client.post("/execute", json=payload)
        assert resp.status_code in (200, 400, 502, 503, 504)

    @pytest.mark.anyio
    async def test_execute_returns_execution_id_on_success(self, agent_client):
        """Force success outcome to verify response format."""
        with patch("agent.main.random.random", return_value=0.0):
            payload = {
                "execution_id": "success-uuid",
                "command_type": "DEPLOY",
                "payload": {},
            }
            resp = await agent_client.post("/execute", json=payload)
            assert resp.status_code == 200
            body = resp.json()
            assert body["status"] == "success"
            assert body["execution_id"] == "success-uuid"

    @pytest.mark.anyio
    async def test_execute_retryable_error_502(self, agent_client):
        """Force retryable error (502)."""
        with patch("agent.main.random.random", side_effect=[0.85, 0.1]):
            payload = {
                "execution_id": "err-uuid",
                "command_type": "DEPLOY",
                "payload": {},
            }
            resp = await agent_client.post("/execute", json=payload)
            assert resp.status_code == 502
            body = resp.json()
            assert body["status"] == "error"

    @pytest.mark.anyio
    async def test_execute_retryable_error_503(self, agent_client):
        """Force retryable error (503)."""
        with patch("agent.main.random.random", side_effect=[0.85, 0.6]):
            payload = {
                "execution_id": "err-uuid",
                "command_type": "DEPLOY",
                "payload": {},
            }
            resp = await agent_client.post("/execute", json=payload)
            assert resp.status_code == 503
            body = resp.json()
            assert body["status"] == "error"

    @pytest.mark.anyio
    async def test_execute_permanent_error_400(self, agent_client):
        """Force permanent error (400)."""
        with patch("agent.main.random.random", side_effect=[0.85, 0.9]):
            payload = {
                "execution_id": "err-uuid",
                "command_type": "DEPLOY",
                "payload": {},
            }
            resp = await agent_client.post("/execute", json=payload)
            assert resp.status_code == 400
            body = resp.json()
            assert body["status"] == "error"

    @pytest.mark.anyio
    async def test_execute_timeout_504(self, agent_client):
        """Force timeout outcome (504)."""
        with patch("agent.main.random.random", return_value=0.95):
            payload = {
                "execution_id": "timeout-uuid",
                "command_type": "DEPLOY",
                "payload": {},
            }
            resp = await agent_client.post("/execute", json=payload)
            assert resp.status_code == 504


class TestAgentRateDistribution:
    @pytest.mark.anyio
    async def test_responses_follow_configured_rates(self, agent_client):
        """Send many requests and verify approximate distribution."""
        results = {"success": 0, "error": 0, "timeout": 0}
        n = 200

        for i in range(n):
            payload = {
                "execution_id": f"dist-{i}",
                "command_type": "DEPLOY",
                "payload": {},
            }
            resp = await agent_client.post("/execute", json=payload)
            if resp.status_code == 200:
                results["success"] += 1
            elif resp.status_code == 504:
                results["timeout"] += 1
            else:
                results["error"] += 1

        # With 200 samples and rates 0.8/0.1/0.1, allow wide tolerance
        assert results["success"] > n * 0.5, f"Too few successes: {results}"
        assert results["success"] < n * 0.98, f"Too many successes: {results}"


class TestAgentLatency:
    @pytest.mark.anyio
    async def test_latency_within_bounds(self):
        """Verify latency is between configured min and max."""
        original = agent.main.settings
        agent.main.settings = AgentSettings(
            success_rate=1.0, error_rate=0.0, timeout_rate=0.0,
            latency_min=50, latency_max=100,
        )
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                payload = {
                    "execution_id": "latency-test",
                    "command_type": "DEPLOY",
                    "payload": {},
                }
                start = time.monotonic()
                resp = await client.post("/execute", json=payload)
                elapsed_ms = (time.monotonic() - start) * 1000

                assert resp.status_code == 200
                assert elapsed_ms >= 40, f"Too fast: {elapsed_ms:.1f}ms (min=50ms)"
                assert elapsed_ms < 200, f"Too slow: {elapsed_ms:.1f}ms (max=100ms)"
        finally:
            agent.main.settings = original


class TestAgentLatencyGuard:
    def test_load_settings_swaps_min_max(self):
        """When LATENCY_MIN > LATENCY_MAX, load_settings swaps them."""
        env = {
            "AGENT_SUCCESS_RATE": "1.0",
            "AGENT_ERROR_RATE": "0.0",
            "AGENT_TIMEOUT_RATE": "0.0",
            "AGENT_LATENCY_MIN": "200",
            "AGENT_LATENCY_MAX": "50",
        }
        with patch.dict("os.environ", env):
            s = agent.main.load_settings()
            assert s.latency_min == 50
            assert s.latency_max == 200
