import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.db.session import get_session
from app.exceptions import ApprovalAlreadyDecidedError, JobNotFoundError
from app.main import app
from app.models.enums import ApprovalStatus, CommandType, ExecutionStatus
from app.schemas.approval import ApprovalRequestSchema
from app.schemas.job import JobCreateSchema
from app.services.approval_service import approve_job, reject_job
from app.services.job_service import create_job


class TestApprovalRequestSchema:
    def test_empty_decided_by_rejected(self):
        with pytest.raises(ValidationError):
            ApprovalRequestSchema(decided_by="")


class TestCreateJobApprovalFlow:
    """Tests for create_job() handling approval-required commands."""

    @pytest.mark.anyio
    @patch("app.services.job_service.settings")
    async def test_approval_required_creates_wait_approval_executions(self, mock_settings, configure_settings):
        """DEPLOY command creates WAIT_APPROVAL executions + Approval record."""
        configure_settings(mock_settings)

        host_id = uuid.uuid4()
        job_id = uuid.uuid4()

        session = AsyncMock()

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        host_result = MagicMock()
        host_result.fetchall.return_value = [(host_id,)]

        # Block query result (no blocks)
        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = []

        session.execute = AsyncMock(side_effect=[insert_result, host_result, blocked_result, MagicMock(), MagicMock()])
        session.flush = AsyncMock()

        data = JobCreateSchema(
            external_id="deploy-approval",
            command_type=CommandType.DEPLOY,
            host_ids=[host_id],
        )

        result_job_id, is_new, queued_ids = await create_job(session, data)

        assert result_job_id == job_id
        assert is_new is True
        assert queued_ids == []

    @pytest.mark.anyio
    @patch("app.services.job_service.settings")
    async def test_approval_required_no_hosts_still_creates_approval(self, mock_settings, configure_settings):
        """DEPLOY with no resolved hosts still creates Approval record."""
        configure_settings(mock_settings)

        job_id = uuid.uuid4()

        session = AsyncMock()

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        host_result = MagicMock()
        host_result.fetchall.return_value = []

        session.execute = AsyncMock(side_effect=[insert_result, host_result, MagicMock()])
        session.flush = AsyncMock()

        data = JobCreateSchema(
            external_id="deploy-no-hosts",
            command_type=CommandType.DEPLOY,
            host_ids=[uuid.uuid4()],
        )

        result_job_id, is_new, queued_ids = await create_job(session, data)

        assert result_job_id == job_id
        assert is_new is True
        assert queued_ids == []
        assert session.execute.await_count == 3
        session.flush.assert_awaited_once()

    @pytest.mark.anyio
    @patch("app.services.job_service.settings")
    async def test_non_approval_command_creates_queued_executions(self, mock_settings, configure_settings):
        """PING command creates QUEUED executions, no Approval."""
        configure_settings(mock_settings)

        host_id = uuid.uuid4()
        job_id = uuid.uuid4()

        session = AsyncMock()

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        host_result = MagicMock()
        host_result.fetchall.return_value = [(host_id,)]

        # Block query result (no blocks)
        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = []

        session.execute = AsyncMock(side_effect=[insert_result, host_result, blocked_result, MagicMock()])
        session.flush = AsyncMock()

        data = JobCreateSchema(
            external_id="ping-no-approval",
            command_type=CommandType.PING,
            host_ids=[host_id],
        )

        result_job_id, is_new, queued_ids = await create_job(session, data)

        assert result_job_id == job_id
        assert is_new is True
        assert len(queued_ids) == 1


class TestApproveJobService:
    @pytest.mark.anyio
    async def test_approve_transitions_to_approved(self):
        """Approve transitions Approval to APPROVED, executions to QUEUED."""
        job_id = uuid.uuid4()
        exec_id_1 = uuid.uuid4()
        exec_id_2 = uuid.uuid4()

        approval = MagicMock()
        approval.status = ApprovalStatus.PENDING

        approval_result = MagicMock()
        approval_result.scalar_one_or_none.return_value = approval

        exec_result = MagicMock()
        exec_result.fetchall.return_value = [(exec_id_1,), (exec_id_2,)]

        session = AsyncMock()
        session.execute = AsyncMock(side_effect=[approval_result, exec_result, MagicMock()])

        execution_ids = await approve_job(session, job_id, "ops-engineer")

        assert approval.status == ApprovalStatus.APPROVED
        assert approval.decided_by == "ops-engineer"
        assert approval.decided_at is not None
        assert set(execution_ids) == {exec_id_1, exec_id_2}

        update_call = session.execute.call_args_list[2]
        update_stmt = update_call[0][0]
        compiled = update_stmt.compile()
        param_values = list(compiled.params.values())
        assert ExecutionStatus.QUEUED in param_values

    @pytest.mark.anyio
    async def test_approve_no_approval_record_raises_404(self):
        """No Approval record raises JobNotFoundError."""
        approval_result = MagicMock()
        approval_result.scalar_one_or_none.return_value = None

        session = AsyncMock()
        session.execute = AsyncMock(return_value=approval_result)

        with pytest.raises(JobNotFoundError):
            await approve_job(session, uuid.uuid4(), "ops-engineer")

    @pytest.mark.anyio
    async def test_approve_already_decided_raises_409(self):
        """Already APPROVED raises ApprovalAlreadyDecidedError."""
        approval = MagicMock()
        approval.status = ApprovalStatus.APPROVED

        approval_result = MagicMock()
        approval_result.scalar_one_or_none.return_value = approval

        session = AsyncMock()
        session.execute = AsyncMock(return_value=approval_result)

        with pytest.raises(ApprovalAlreadyDecidedError):
            await approve_job(session, uuid.uuid4(), "ops-engineer")


class TestRejectJobService:
    @pytest.mark.anyio
    async def test_reject_transitions_to_rejected(self):
        """Reject transitions Approval to REJECTED, executions to CANCELLED."""
        job_id = uuid.uuid4()

        approval = MagicMock()
        approval.status = ApprovalStatus.PENDING

        approval_result = MagicMock()
        approval_result.scalar_one_or_none.return_value = approval

        session = AsyncMock()
        session.execute = AsyncMock(side_effect=[approval_result, MagicMock()])

        await reject_job(session, job_id, "ops-engineer")

        assert approval.status == ApprovalStatus.REJECTED
        assert approval.decided_by == "ops-engineer"
        assert approval.decided_at is not None

        update_call = session.execute.call_args_list[1]
        update_stmt = update_call[0][0]
        compiled = update_stmt.compile()
        param_values = list(compiled.params.values())
        assert ExecutionStatus.CANCELLED in param_values

    @pytest.mark.anyio
    async def test_reject_no_approval_record_raises_404(self):
        """Non-existent job raises JobNotFoundError."""
        approval_result = MagicMock()
        approval_result.scalar_one_or_none.return_value = None

        session = AsyncMock()
        session.execute = AsyncMock(return_value=approval_result)

        with pytest.raises(JobNotFoundError):
            await reject_job(session, uuid.uuid4(), "ops-engineer")

    @pytest.mark.anyio
    async def test_reject_already_decided_raises_409(self):
        """Already REJECTED raises ApprovalAlreadyDecidedError."""
        approval = MagicMock()
        approval.status = ApprovalStatus.REJECTED

        approval_result = MagicMock()
        approval_result.scalar_one_or_none.return_value = approval

        session = AsyncMock()
        session.execute = AsyncMock(return_value=approval_result)

        with pytest.raises(ApprovalAlreadyDecidedError):
            await reject_job(session, uuid.uuid4(), "ops-engineer")


class TestSelectForUpdateConcurrency:
    """Verify select_for_update() is used for concurrency safety."""

    @pytest.mark.anyio
    async def test_approve_uses_select_for_update(self):
        approval = MagicMock()
        approval.status = ApprovalStatus.PENDING

        approval_result = MagicMock()
        approval_result.scalar_one_or_none.return_value = approval

        exec_result = MagicMock()
        exec_result.fetchall.return_value = []

        session = AsyncMock()
        session.execute = AsyncMock(side_effect=[approval_result, exec_result])

        await approve_job(session, uuid.uuid4(), "ops-engineer")

        select_call = session.execute.call_args_list[0]
        select_stmt = select_call[0][0]
        compiled_sql = str(select_stmt.compile(compile_kwargs={"literal_binds": True}))
        assert "FOR UPDATE" in compiled_sql

    @pytest.mark.anyio
    async def test_reject_uses_select_for_update(self):
        approval = MagicMock()
        approval.status = ApprovalStatus.PENDING

        approval_result = MagicMock()
        approval_result.scalar_one_or_none.return_value = approval

        session = AsyncMock()
        session.execute = AsyncMock(side_effect=[approval_result, MagicMock()])

        await reject_job(session, uuid.uuid4(), "ops-engineer")

        select_call = session.execute.call_args_list[0]
        select_stmt = select_call[0][0]
        compiled_sql = str(select_stmt.compile(compile_kwargs={"literal_binds": True}))
        assert "FOR UPDATE" in compiled_sql


class TestApproveEndpoint:
    @pytest.mark.anyio
    @patch("app.api.jobs.execute_on_host")
    @patch("app.api.jobs.approval_service")
    async def test_approve_returns_200(self, mock_service, mock_celery, client):
        """POST /jobs/{id}/approve succeeds."""
        job_id = uuid.uuid4()
        exec_ids = [uuid.uuid4(), uuid.uuid4()]
        mock_service.approve_job = AsyncMock(return_value=exec_ids)

        async with client:
            resp = await client.post(
                f"/jobs/{job_id}/approve",
                json={"decided_by": "ops-engineer"},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "approved"
        assert data["executions_queued"] == 2
        assert mock_celery.delay.call_count == 2

    @pytest.mark.anyio
    @patch("app.api.jobs.execute_on_host")
    @patch("app.api.jobs.approval_service")
    async def test_approve_dispatches_after_commit(self, mock_service, mock_celery, client, override_session):
        """Celery dispatch happens AFTER commit."""
        job_id = uuid.uuid4()
        exec_ids = [uuid.uuid4()]
        mock_service.approve_job = AsyncMock(return_value=exec_ids)

        call_order = []

        class _OrderTrackingSession:
            def begin(self):
                return self

            async def __aenter__(self):
                call_order.append("begin_enter")
                return self

            async def __aexit__(self, *args):
                call_order.append("begin_exit")

        def track_delay(*args):
            call_order.append("delay")

        mock_celery.delay = MagicMock(side_effect=track_delay)

        tracking_session = _OrderTrackingSession()
        app.dependency_overrides[get_session] = override_session(tracking_session)

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as c:
                resp = await c.post(
                    f"/jobs/{job_id}/approve",
                    json={"decided_by": "ops-engineer"},
                )

            assert resp.status_code == 200
            assert call_order == ["begin_enter", "begin_exit", "delay"]
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.anyio
    @patch("app.api.jobs.approval_service")
    async def test_approve_already_decided_returns_409(self, mock_service, client):
        """Already decided returns 409."""
        job_id = uuid.uuid4()
        mock_service.approve_job = AsyncMock(
            side_effect=ApprovalAlreadyDecidedError(f"Approval for job {job_id} already APPROVED")
        )

        async with client:
            resp = await client.post(
                f"/jobs/{job_id}/approve",
                json={"decided_by": "ops-engineer"},
            )

        assert resp.status_code == 409
        assert resp.json()["error"] == "APPROVAL_ALREADY_DECIDED"

    @pytest.mark.anyio
    @patch("app.api.jobs.approval_service")
    async def test_approve_not_found_returns_404(self, mock_service, client):
        """No approval record or non-existent job returns 404."""
        job_id = uuid.uuid4()
        mock_service.approve_job = AsyncMock(
            side_effect=JobNotFoundError(f"No approval found for job {job_id}")
        )

        async with client:
            resp = await client.post(
                f"/jobs/{job_id}/approve",
                json={"decided_by": "ops-engineer"},
            )

        assert resp.status_code == 404
        assert resp.json()["error"] == "JOB_NOT_FOUND"

    @pytest.mark.anyio
    async def test_approve_empty_decided_by_returns_422(self, client):
        """Empty decided_by rejected by schema validation."""
        job_id = uuid.uuid4()
        async with client:
            resp = await client.post(
                f"/jobs/{job_id}/approve",
                json={"decided_by": ""},
            )
        assert resp.status_code == 422


class TestRejectEndpoint:
    @pytest.mark.anyio
    @patch("app.api.jobs.approval_service")
    async def test_reject_returns_200(self, mock_service, client):
        """POST /jobs/{id}/reject succeeds."""
        job_id = uuid.uuid4()
        mock_service.reject_job = AsyncMock(return_value=None)

        async with client:
            resp = await client.post(
                f"/jobs/{job_id}/reject",
                json={"decided_by": "ops-engineer"},
            )

        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"

    @pytest.mark.anyio
    @patch("app.api.jobs.approval_service")
    async def test_reject_already_decided_returns_409(self, mock_service, client):
        """Already decided returns 409."""
        job_id = uuid.uuid4()
        mock_service.reject_job = AsyncMock(
            side_effect=ApprovalAlreadyDecidedError(f"Approval for job {job_id} already REJECTED")
        )

        async with client:
            resp = await client.post(
                f"/jobs/{job_id}/reject",
                json={"decided_by": "ops-engineer"},
            )

        assert resp.status_code == 409
        assert resp.json()["error"] == "APPROVAL_ALREADY_DECIDED"

    @pytest.mark.anyio
    @patch("app.api.jobs.approval_service")
    async def test_reject_not_found_returns_404(self, mock_service, client):
        """Non-existent job returns 404."""
        job_id = uuid.uuid4()
        mock_service.reject_job = AsyncMock(
            side_effect=JobNotFoundError(f"No approval found for job {job_id}")
        )

        async with client:
            resp = await client.post(
                f"/jobs/{job_id}/reject",
                json={"decided_by": "ops-engineer"},
            )

        assert resp.status_code == 404
        assert resp.json()["error"] == "JOB_NOT_FOUND"

    @pytest.mark.anyio
    async def test_reject_empty_decided_by_returns_422(self, client):
        """Empty decided_by rejected by schema validation."""
        job_id = uuid.uuid4()
        async with client:
            resp = await client.post(
                f"/jobs/{job_id}/reject",
                json={"decided_by": ""},
            )
        assert resp.status_code == 422


class TestWebhookApprovalIntegration:
    """Tests webhook + approval flow interaction via mocked service."""

    @pytest.mark.anyio
    @patch("app.api.webhook.execute_on_host")
    @patch("app.api.webhook.job_service")
    async def test_webhook_approval_required_no_dispatch(self, mock_service, mock_celery, client):
        """Webhook with approval-required command returns empty queued_ids, no dispatch."""
        job_id = uuid.uuid4()
        mock_service.create_job = AsyncMock(return_value=(job_id, True, []))

        async with client:
            resp = await client.post("/webhook/jobs", json={
                "external_id": "deploy-needs-approval",
                "command_type": "DEPLOY",
                "host_ids": [str(uuid.uuid4())],
            })

        assert resp.status_code == 201
        mock_celery.delay.assert_not_called()

    @pytest.mark.anyio
    @patch("app.api.webhook.execute_on_host")
    @patch("app.api.webhook.job_service")
    async def test_webhook_non_approval_dispatches(self, mock_service, mock_celery, client):
        """Webhook with non-approval command dispatches immediately."""
        job_id = uuid.uuid4()
        exec_id = uuid.uuid4()
        mock_service.create_job = AsyncMock(return_value=(job_id, True, [exec_id]))

        async with client:
            resp = await client.post("/webhook/jobs", json={
                "external_id": "ping-no-approval",
                "command_type": "PING",
                "host_ids": [str(uuid.uuid4())],
            })

        assert resp.status_code == 201
        mock_celery.delay.assert_called_once_with(str(exec_id))

    @pytest.mark.anyio
    @patch("app.api.webhook.execute_on_host")
    @patch("app.api.webhook.job_service")
    async def test_duplicate_webhook_no_side_effects(self, mock_service, mock_celery, client):
        """Duplicate webhook returns existing job, no new Approval."""
        job_id = uuid.uuid4()
        mock_service.create_job = AsyncMock(return_value=(job_id, False, []))

        async with client:
            resp = await client.post("/webhook/jobs", json={
                "external_id": "deploy-duplicate",
                "command_type": "DEPLOY",
                "host_ids": [str(uuid.uuid4())],
            })

        assert resp.status_code == 200
        assert resp.json()["job_id"] == str(job_id)
        mock_celery.delay.assert_not_called()
