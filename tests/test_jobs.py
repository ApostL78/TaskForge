import uuid
from datetime import datetime, timezone
from unittest.mock import ANY, AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.exceptions import JobNotFoundError
from app.main import app
from app.models.enums import CommandType, ExecutionStatus
from app.schemas.execution import ExecutionResponseSchema
from app.services.job_service import (
    _compute_overall_status,
    get_job_executions,
    get_job_status,
)


def _make_job_row(**overrides):
    defaults = {
        "id": uuid.uuid4(),
        "external_id": "deploy-42",
        "command_type": CommandType.DEPLOY,
        "created_at": datetime.now(timezone.utc),
    }
    defaults.update(overrides)
    row = MagicMock()
    for k, v in defaults.items():
        setattr(row, k, v)
    return row


def _make_execution_mock(**overrides):
    defaults = {
        "id": uuid.uuid4(),
        "job_id": uuid.uuid4(),
        "host_id": uuid.uuid4(),
        "status": ExecutionStatus.QUEUED,
        "attempt": 0,
        "max_retries": 3,
        "timeout_seconds": 300,
        "error_message": None,
        "started_at": None,
        "completed_at": None,
        "created_at": datetime.now(timezone.utc),
    }
    defaults.update(overrides)
    obj = MagicMock()
    for k, v in defaults.items():
        setattr(obj, k, v)
    return obj


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


class TestGetJobStatus:

    @pytest.mark.anyio
    async def test_returns_aggregated_counts(self, mock_session):
        job_id = uuid.uuid4()
        now = datetime.now(timezone.utc)

        job_row = _make_job_row(id=job_id, created_at=now)

        job_result = MagicMock()
        job_result.one_or_none.return_value = job_row

        agg_result = MagicMock()
        agg_result.fetchall.return_value = [
            (ExecutionStatus.SUCCESS, 30),
            (ExecutionStatus.FAILED, 5),
            (ExecutionStatus.RUNNING, 10),
            (ExecutionStatus.QUEUED, 5),
        ]

        mock_session.execute = AsyncMock(side_effect=[job_result, agg_result])

        result = await get_job_status(mock_session, job_id)

        assert result["execution_counts"] == {
            "SUCCESS": 30,
            "FAILED": 5,
            "RUNNING": 10,
            "QUEUED": 5,
        }
        assert result["status"] == "RUNNING"
        assert result["id"] == job_id
        assert result["external_id"] == "deploy-42"
        assert result["command_type"] == CommandType.DEPLOY
        assert result["created_at"] == now

    @pytest.mark.anyio
    async def test_not_found_raises(self, mock_session):
        job_result = MagicMock()
        job_result.one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=job_result)

        with pytest.raises(JobNotFoundError):
            await get_job_status(mock_session, uuid.uuid4())

    @pytest.mark.anyio
    async def test_no_executions_returns_new(self, mock_session):
        job_id = uuid.uuid4()
        now = datetime.now(timezone.utc)

        job_row = _make_job_row(
            id=job_id, external_id="deploy-empty",
            command_type=CommandType.PING, created_at=now,
        )

        job_result = MagicMock()
        job_result.one_or_none.return_value = job_row

        agg_result = MagicMock()
        agg_result.fetchall.return_value = []

        mock_session.execute = AsyncMock(side_effect=[job_result, agg_result])

        result = await get_job_status(mock_session, job_id)

        assert result["status"] == "NEW"
        assert result["execution_counts"] == {}

    @pytest.mark.anyio
    async def test_all_success_returns_success(self, mock_session):
        job_id = uuid.uuid4()
        now = datetime.now(timezone.utc)

        job_row = _make_job_row(id=job_id, external_id="deploy-ok", created_at=now)

        job_result = MagicMock()
        job_result.one_or_none.return_value = job_row

        agg_result = MagicMock()
        agg_result.fetchall.return_value = [(ExecutionStatus.SUCCESS, 10)]

        mock_session.execute = AsyncMock(side_effect=[job_result, agg_result])

        result = await get_job_status(mock_session, job_id)

        assert result["status"] == "SUCCESS"


class TestGetJobExecutions:

    @pytest.mark.anyio
    async def test_returns_paginated_results(self, mock_session):
        job_id = uuid.uuid4()
        exec_id = uuid.uuid4()
        host_id = uuid.uuid4()
        now = datetime.now(timezone.utc)

        count_result = MagicMock()
        count_result.scalar.return_value = 1

        exec_obj = _make_execution_mock(
            id=exec_id, job_id=job_id, host_id=host_id,
            status=ExecutionStatus.FAILED, attempt=3,
            error_message="Connection refused",
            started_at=now, completed_at=now, created_at=now,
        )

        items_result = MagicMock()
        items_result.scalars.return_value.all.return_value = [exec_obj]

        mock_session.execute = AsyncMock(
            side_effect=[count_result, items_result]
        )

        result = await get_job_executions(
            mock_session, job_id, status=ExecutionStatus.FAILED, page=1, size=20
        )

        assert result["total"] == 1
        assert result["page"] == 1
        assert result["size"] == 20
        assert len(result["items"]) == 1
        assert result["items"][0]["status"] == "FAILED"
        assert result["items"][0]["id"] == str(exec_id)
        assert mock_session.execute.await_count == 2

    @pytest.mark.anyio
    async def test_not_found_raises(self, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0

        exists_result = MagicMock()
        exists_result.scalar_one_or_none.return_value = None

        mock_session.execute = AsyncMock(
            side_effect=[count_result, exists_result]
        )

        with pytest.raises(JobNotFoundError):
            await get_job_executions(mock_session, uuid.uuid4())

    @pytest.mark.anyio
    async def test_defaults_page_1_size_20(self, mock_session):
        job_id = uuid.uuid4()

        count_result = MagicMock()
        count_result.scalar.return_value = 0

        exists_result = MagicMock()
        exists_result.scalar_one_or_none.return_value = job_id

        mock_session.execute = AsyncMock(
            side_effect=[count_result, exists_result]
        )

        result = await get_job_executions(mock_session, job_id)

        assert result["page"] == 1
        assert result["size"] == 20
        assert result["total"] == 0
        assert result["items"] == []
        assert mock_session.execute.await_count == 2

    @pytest.mark.anyio
    async def test_no_status_filter(self, mock_session):
        """Without status filter, all executions are returned."""
        job_id = uuid.uuid4()
        now = datetime.now(timezone.utc)

        count_result = MagicMock()
        count_result.scalar.return_value = 2

        exec1 = _make_execution_mock(
            job_id=job_id, status=ExecutionStatus.SUCCESS,
            attempt=1, started_at=now, completed_at=now, created_at=now,
        )

        exec2 = _make_execution_mock(
            job_id=job_id, status=ExecutionStatus.FAILED,
            attempt=3, error_message="Error",
            started_at=now, completed_at=now, created_at=now,
        )

        items_result = MagicMock()
        items_result.scalars.return_value.all.return_value = [exec1, exec2]

        mock_session.execute = AsyncMock(
            side_effect=[count_result, items_result]
        )

        result = await get_job_executions(mock_session, job_id, status=None)

        assert result["total"] == 2
        assert len(result["items"]) == 2
        assert mock_session.execute.await_count == 2


class TestGetJobEndpoint:

    @pytest.mark.anyio
    @patch("app.api.jobs.job_service.get_job_status")
    async def test_returns_job_status(self, mock_get_status, client):
        job_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        mock_get_status.return_value = {
            "id": job_id,
            "external_id": "deploy-42",
            "command_type": CommandType.DEPLOY,
            "status": "RUNNING",
            "execution_counts": {"RUNNING": 5, "QUEUED": 3},
            "created_at": now,
        }

        resp = await client.get(f"/jobs/{job_id}")

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "RUNNING"
        assert "execution_counts" in data
        assert data["execution_counts"]["RUNNING"] == 5
        assert data["command_type"] == "DEPLOY"
        mock_get_status.assert_called_once_with(ANY, job_id)

    @pytest.mark.anyio
    @patch("app.api.jobs.job_service.get_job_status")
    async def test_job_not_found_returns_404(self, mock_get_status, client):
        job_id = uuid.uuid4()
        mock_get_status.side_effect = JobNotFoundError(f"Job {job_id} not found")

        resp = await client.get(f"/jobs/{job_id}")

        assert resp.status_code == 404
        data = resp.json()
        assert data["error"] == "JOB_NOT_FOUND"

    @pytest.mark.anyio
    async def test_invalid_uuid_returns_422(self, client):
        resp = await client.get("/jobs/not-a-uuid")

        assert resp.status_code == 422


class TestGetJobExecutionsEndpoint:

    @pytest.mark.anyio
    @patch("app.api.jobs.job_service.get_job_executions")
    async def test_returns_paginated_executions(self, mock_get_execs, client):
        job_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        mock_get_execs.return_value = {
            "items": [
                {
                    "id": str(uuid.uuid4()),
                    "job_id": str(job_id),
                    "host_id": str(uuid.uuid4()),
                    "status": "FAILED",
                    "attempt": 3,
                    "max_retries": 3,
                    "timeout_seconds": 300,
                    "error_message": "Connection refused",
                    "started_at": now.isoformat(),
                    "completed_at": now.isoformat(),
                    "created_at": now.isoformat(),
                },
            ],
            "total": 1,
            "page": 1,
            "size": 20,
        }

        resp = await client.get(f"/jobs/{job_id}/executions?status=FAILED")

        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["status"] == "FAILED"
        mock_get_execs.assert_called_once_with(ANY, job_id, ExecutionStatus.FAILED, 1, 20)

    @pytest.mark.anyio
    @patch("app.api.jobs.job_service.get_job_executions")
    async def test_default_pagination(self, mock_get_execs, client):
        job_id = uuid.uuid4()
        mock_get_execs.return_value = {
            "items": [],
            "total": 0,
            "page": 1,
            "size": 20,
        }

        resp = await client.get(f"/jobs/{job_id}/executions")

        assert resp.status_code == 200
        mock_get_execs.assert_called_once_with(ANY, job_id, None, 1, 20)

    @pytest.mark.anyio
    @patch("app.api.jobs.job_service.get_job_executions")
    async def test_custom_pagination(self, mock_get_execs, client):
        job_id = uuid.uuid4()
        mock_get_execs.return_value = {
            "items": [],
            "total": 50,
            "page": 2,
            "size": 10,
        }

        resp = await client.get(f"/jobs/{job_id}/executions?page=2&size=10")

        assert resp.status_code == 200
        mock_get_execs.assert_called_once_with(ANY, job_id, None, 2, 10)

    @pytest.mark.anyio
    async def test_page_zero_returns_422(self, client):
        job_id = uuid.uuid4()
        resp = await client.get(f"/jobs/{job_id}/executions?page=0")
        assert resp.status_code == 422

    @pytest.mark.anyio
    async def test_size_over_100_returns_422(self, client):
        job_id = uuid.uuid4()
        resp = await client.get(f"/jobs/{job_id}/executions?size=101")
        assert resp.status_code == 422

    @pytest.mark.anyio
    async def test_size_zero_returns_422(self, client):
        job_id = uuid.uuid4()
        resp = await client.get(f"/jobs/{job_id}/executions?size=0")
        assert resp.status_code == 422

    @pytest.mark.anyio
    @patch("app.api.jobs.job_service.get_job_executions")
    async def test_not_found_returns_404(self, mock_get_execs, client):
        job_id = uuid.uuid4()
        mock_get_execs.side_effect = JobNotFoundError(f"Job {job_id} not found")

        resp = await client.get(f"/jobs/{job_id}/executions")

        assert resp.status_code == 404
        data = resp.json()
        assert data["error"] == "JOB_NOT_FOUND"

    @pytest.mark.anyio
    @patch("app.api.jobs.job_service.get_job_executions")
    async def test_size_at_max_accepted(self, mock_get_execs, client):
        job_id = uuid.uuid4()
        mock_get_execs.return_value = {"items": [], "total": 0, "page": 1, "size": 100}

        resp = await client.get(f"/jobs/{job_id}/executions?size=100")

        assert resp.status_code == 200


class TestComputeOverallStatus:

    @pytest.mark.parametrize(
        "counts, expected",
        [
            ({}, "NEW"),
            ({"RUNNING": 5, "QUEUED": 3, "SUCCESS": 10}, "RUNNING"),
            ({"QUEUED": 3, "SUCCESS": 10}, "QUEUED"),
            ({"WAIT_APPROVAL": 2, "SUCCESS": 10}, "WAIT_APPROVAL"),
            ({"NEW": 1, "SUCCESS": 10}, "NEW"),
            ({"SUCCESS": 50}, "SUCCESS"),
            ({"FAILED": 5, "SUCCESS": 30}, "FAILED"),
            ({"TIMEOUT": 2, "SUCCESS": 30}, "FAILED"),
            ({"CANCELLED": 10}, "CANCELLED"),
            ({"BLOCKED": 10}, "BLOCKED"),
            ({"FAILED": 1, "CANCELLED": 5}, "FAILED"),
            ({"TIMEOUT": 3}, "FAILED"),
            ({"SUCCESS": 10, "CANCELLED": 2}, "SUCCESS"),
        ],
        ids=[
            "empty_counts_returns_new",
            "running_takes_priority",
            "queued_takes_priority_over_terminal",
            "wait_approval_takes_priority",
            "new_takes_priority_over_terminal",
            "all_success",
            "failed_in_terminal",
            "timeout_in_terminal",
            "all_cancelled",
            "all_blocked",
            "mixed_failed_and_cancelled",
            "only_timeout_no_failed",
            "success_priority_over_cancelled",
        ],
    )
    def test_status_computation(self, counts, expected):
        assert _compute_overall_status(counts) == expected

    def test_unexpected_combination_raises(self):
        with pytest.raises(ValueError, match="Unexpected execution status combination"):
            _compute_overall_status({"NONEXISTENT": 1})


class TestResponseSerialization:

    def test_schema_serializes_with_nulls(self):
        now = datetime.now(timezone.utc)
        exec_obj = _make_execution_mock(
            status=ExecutionStatus.QUEUED,
            started_at=None, completed_at=None,
            error_message=None, created_at=now,
        )

        result = ExecutionResponseSchema.model_validate(
            exec_obj, from_attributes=True
        ).model_dump()

        assert result["started_at"] is None
        assert result["completed_at"] is None
        assert result["error_message"] is None
        assert result["status"] == ExecutionStatus.QUEUED
        assert result["created_at"] == now

    def test_schema_json_mode_serializes_to_strings(self):
        now = datetime.now(timezone.utc)
        exec_id = uuid.uuid4()
        exec_obj = _make_execution_mock(
            id=exec_id, status=ExecutionStatus.FAILED,
            attempt=2, error_message="Error",
            started_at=now, completed_at=now, created_at=now,
        )

        result = ExecutionResponseSchema.model_validate(
            exec_obj, from_attributes=True
        ).model_dump(mode="json")

        assert result["id"] == str(exec_id)
        assert result["status"] == "FAILED"
        assert isinstance(result["created_at"], str)
