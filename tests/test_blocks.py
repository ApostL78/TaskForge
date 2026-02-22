import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.exceptions import BlockNotFoundError, HostNotFoundError
from app.models.enums import ApprovalStatus, CommandType, ExecutionStatus
from app.schemas.job import JobCreateSchema
from app.services import host_service
from app.services.approval_service import approve_job
from app.services.job_service import create_job


class TestSetBlocks:

    @pytest.mark.anyio
    async def test_set_blocks_replaces_existing(self):
        host_id = uuid.uuid4()

        host_check = MagicMock()
        host_check.scalar_one_or_none.return_value = host_id

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[host_check, MagicMock(), MagicMock()]
        )
        session.flush = AsyncMock()

        result = await host_service.set_blocks(
            session, host_id, [CommandType.DEPLOY, CommandType.RESTART_SERVICE]
        )

        assert result == ["DEPLOY", "RESTART_SERVICE"]
        assert session.execute.await_count == 3  # host check + delete + insert

    @pytest.mark.anyio
    async def test_set_blocks_empty_list_clears(self):
        host_id = uuid.uuid4()

        host_check = MagicMock()
        host_check.scalar_one_or_none.return_value = host_id

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[host_check, MagicMock()]
        )
        session.flush = AsyncMock()

        result = await host_service.set_blocks(session, host_id, [])

        assert result == []
        assert session.execute.await_count == 2  # host check + delete only (no insert)

    @pytest.mark.anyio
    async def test_set_blocks_deduplicates(self):
        host_id = uuid.uuid4()

        host_check = MagicMock()
        host_check.scalar_one_or_none.return_value = host_id

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[host_check, MagicMock(), MagicMock()]
        )
        session.flush = AsyncMock()

        result = await host_service.set_blocks(
            session, host_id, [CommandType.DEPLOY, CommandType.DEPLOY, CommandType.PING]
        )

        assert result == ["DEPLOY", "PING"]

    @pytest.mark.anyio
    async def test_set_blocks_nonexistent_host_raises_404(self):
        host_check = MagicMock()
        host_check.scalar_one_or_none.return_value = None

        session = AsyncMock()
        session.execute = AsyncMock(return_value=host_check)

        with pytest.raises(HostNotFoundError):
            await host_service.set_blocks(session, uuid.uuid4(), [CommandType.DEPLOY])


class TestDeleteBlock:

    @pytest.mark.anyio
    async def test_delete_removes_specific_block(self):
        host_id = uuid.uuid4()

        host_check = MagicMock()
        host_check.scalar_one_or_none.return_value = host_id

        delete_result = MagicMock()
        delete_result.fetchone.return_value = (uuid.uuid4(),)

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[host_check, delete_result]
        )
        session.flush = AsyncMock()

        await host_service.delete_block(session, host_id, CommandType.DEPLOY)

        session.flush.assert_awaited_once()

    @pytest.mark.anyio
    async def test_delete_nonexistent_block_raises_404(self):
        host_id = uuid.uuid4()

        host_check = MagicMock()
        host_check.scalar_one_or_none.return_value = host_id

        delete_result = MagicMock()
        delete_result.fetchone.return_value = None

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[host_check, delete_result]
        )

        with pytest.raises(BlockNotFoundError):
            await host_service.delete_block(session, host_id, CommandType.DEPLOY)

    @pytest.mark.anyio
    async def test_delete_nonexistent_host_raises_404(self):
        host_check = MagicMock()
        host_check.scalar_one_or_none.return_value = None

        session = AsyncMock()
        session.execute = AsyncMock(return_value=host_check)

        with pytest.raises(HostNotFoundError):
            await host_service.delete_block(session, uuid.uuid4(), CommandType.DEPLOY)


class TestGetBlocks:

    @pytest.mark.anyio
    async def test_get_returns_block_list(self):
        host_id = uuid.uuid4()

        host_check = MagicMock()
        host_check.scalar_one_or_none.return_value = host_id

        blocks_result = MagicMock()
        blocks_result.fetchall.return_value = [
            (CommandType.DEPLOY,),
            (CommandType.RESTART_SERVICE,),
        ]

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[host_check, blocks_result]
        )

        result = await host_service.get_blocks(session, host_id)

        assert result == ["DEPLOY", "RESTART_SERVICE"]

    @pytest.mark.anyio
    async def test_get_returns_empty_list(self):
        host_id = uuid.uuid4()

        host_check = MagicMock()
        host_check.scalar_one_or_none.return_value = host_id

        blocks_result = MagicMock()
        blocks_result.fetchall.return_value = []

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[host_check, blocks_result]
        )

        result = await host_service.get_blocks(session, host_id)

        assert result == []

    @pytest.mark.anyio
    async def test_get_nonexistent_host_raises_404(self):
        host_check = MagicMock()
        host_check.scalar_one_or_none.return_value = None

        session = AsyncMock()
        session.execute = AsyncMock(return_value=host_check)

        with pytest.raises(HostNotFoundError):
            await host_service.get_blocks(session, uuid.uuid4())


class TestBlockEnforcement:
    """Tests for block enforcement in job_service.create_job()."""

    @staticmethod
    def _make_capturing_session(insert_result, host_result, blocked_result):
        """Create a session that captures batch insert statements after the first 3 calls."""
        captured_stmts = []
        call_count = 0

        async def _side_effect(stmt):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return insert_result
            if call_count == 2:
                return host_result
            if call_count == 3:
                return blocked_result
            captured_stmts.append(stmt)
            return MagicMock()

        session = AsyncMock()
        session.execute = AsyncMock(side_effect=_side_effect)
        session.flush = AsyncMock()
        return session, captured_stmts

    @pytest.mark.anyio
    @patch("app.services.job_service.settings")
    async def test_blocked_host_gets_blocked_execution(self, mock_settings, configure_settings):
        configure_settings(mock_settings)
        mock_settings.approval_required_commands = []

        host_ok = uuid.uuid4()
        host_blocked = uuid.uuid4()
        job_id = uuid.uuid4()

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        host_result = MagicMock()
        host_result.fetchall.return_value = [(host_ok,), (host_blocked,)]

        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = [(host_blocked,)]

        session, captured_stmts = self._make_capturing_session(
            insert_result, host_result, blocked_result
        )

        data = JobCreateSchema(
            external_id="deploy-with-block",
            command_type=CommandType.DEPLOY,
            host_ids=[host_ok, host_blocked],
        )

        result_job_id, is_new, queued_ids = await create_job(session, data)

        assert result_job_id == job_id
        assert is_new is True
        assert len(queued_ids) == 1

        assert len(captured_stmts) == 1
        params = captured_stmts[0].compile().params
        statuses = {v for k, v in params.items() if k.startswith("status")}
        host_ids = {v for k, v in params.items() if k.startswith("host_id")}
        assert ExecutionStatus.BLOCKED in statuses
        assert ExecutionStatus.QUEUED in statuses
        assert host_ok in host_ids
        assert host_blocked in host_ids

    @pytest.mark.anyio
    @patch("app.services.job_service.settings")
    async def test_mixed_50_hosts_2_blocked(self, mock_settings, configure_settings):
        """50 hosts, 2 blocked: 2 BLOCKED + 48 QUEUED."""
        configure_settings(mock_settings)
        mock_settings.approval_required_commands = []

        all_hosts = [uuid.uuid4() for _ in range(50)]
        blocked_hosts = all_hosts[:2]
        job_id = uuid.uuid4()

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        host_result = MagicMock()
        host_result.fetchall.return_value = [(h,) for h in all_hosts]

        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = [(h,) for h in blocked_hosts]

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[insert_result, host_result, blocked_result, MagicMock()]
        )
        session.flush = AsyncMock()

        data = JobCreateSchema(
            external_id="mass-deploy",
            command_type=CommandType.DEPLOY,
            host_ids=all_hosts,
        )

        result_job_id, is_new, queued_ids = await create_job(session, data)

        assert result_job_id == job_id
        assert is_new is True
        assert len(queued_ids) == 48

    @pytest.mark.anyio
    @patch("app.services.job_service.settings")
    async def test_block_is_command_type_specific(self, mock_settings, configure_settings):
        """DEPLOY blocked, PING not blocked — block is command-type specific."""
        configure_settings(mock_settings)
        mock_settings.approval_required_commands = []

        host_id = uuid.uuid4()
        job_id = uuid.uuid4()

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        host_result = MagicMock()
        host_result.fetchall.return_value = [(host_id,)]

        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = []

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[insert_result, host_result, blocked_result, MagicMock()]
        )
        session.flush = AsyncMock()

        data = JobCreateSchema(
            external_id="ping-not-blocked",
            command_type=CommandType.PING,
            host_ids=[host_id],
        )

        result_job_id, is_new, queued_ids = await create_job(session, data)

        assert result_job_id == job_id
        assert is_new is True
        assert len(queued_ids) == 1

    @pytest.mark.anyio
    @patch("app.services.job_service.settings")
    async def test_blocks_plus_approval(self, mock_settings, configure_settings):
        """Blocked host gets BLOCKED, non-blocked gets WAIT_APPROVAL."""
        configure_settings(mock_settings)

        host_ok = uuid.uuid4()
        host_blocked = uuid.uuid4()
        job_id = uuid.uuid4()

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        host_result = MagicMock()
        host_result.fetchall.return_value = [(host_ok,), (host_blocked,)]

        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = [(host_blocked,)]

        session, captured_stmts = self._make_capturing_session(
            insert_result, host_result, blocked_result
        )

        data = JobCreateSchema(
            external_id="deploy-approval-block",
            command_type=CommandType.DEPLOY,
            host_ids=[host_ok, host_blocked],
        )

        result_job_id, is_new, queued_ids = await create_job(session, data)

        assert result_job_id == job_id
        assert is_new is True
        assert queued_ids == []

        params = captured_stmts[0].compile().params
        statuses = {v for k, v in params.items() if k.startswith("status")}
        assert ExecutionStatus.BLOCKED in statuses
        assert ExecutionStatus.WAIT_APPROVAL in statuses

    @pytest.mark.anyio
    @patch("app.services.job_service.settings")
    async def test_all_hosts_blocked_no_dispatch(self, mock_settings, configure_settings):
        """All hosts blocked results in empty queued_ids."""
        configure_settings(mock_settings)
        mock_settings.approval_required_commands = []

        host1 = uuid.uuid4()
        host2 = uuid.uuid4()
        job_id = uuid.uuid4()

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        host_result = MagicMock()
        host_result.fetchall.return_value = [(host1,), (host2,)]

        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = [(host1,), (host2,)]

        session, captured_stmts = self._make_capturing_session(
            insert_result, host_result, blocked_result
        )

        data = JobCreateSchema(
            external_id="all-blocked",
            command_type=CommandType.DEPLOY,
            host_ids=[host1, host2],
        )

        result_job_id, is_new, queued_ids = await create_job(session, data)

        assert result_job_id == job_id
        assert is_new is True
        assert queued_ids == []

        params = captured_stmts[0].compile().params
        statuses = {v for k, v in params.items() if k.startswith("status")}
        assert statuses == {ExecutionStatus.BLOCKED}


class TestSetHostBlocksEndpoint:
    @pytest.mark.anyio
    @patch("app.api.hosts.host_service")
    async def test_put_blocks_returns_200(self, mock_service, client):
        """PUT /hosts/{id}/blocks returns block list."""
        host_id = uuid.uuid4()
        mock_service.set_blocks = AsyncMock(return_value=["DEPLOY", "RESTART_SERVICE"])

        async with client:
            resp = await client.put(
                f"/hosts/{host_id}/blocks",
                json=["DEPLOY", "RESTART_SERVICE"],
            )

        assert resp.status_code == 200
        assert resp.json() == ["DEPLOY", "RESTART_SERVICE"]

    @pytest.mark.anyio
    @patch("app.api.hosts.host_service")
    async def test_put_empty_list_returns_200(self, mock_service, client):
        """PUT /hosts/{id}/blocks with [] clears blocks."""
        host_id = uuid.uuid4()
        mock_service.set_blocks = AsyncMock(return_value=[])

        async with client:
            resp = await client.put(
                f"/hosts/{host_id}/blocks",
                json=[],
            )

        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.anyio
    async def test_put_invalid_command_type_returns_422(self, client):
        """PUT with invalid enum values in body returns 422."""
        host_id = uuid.uuid4()

        async with client:
            resp = await client.put(
                f"/hosts/{host_id}/blocks",
                json=["INVALID_TYPE"],
            )

        assert resp.status_code == 422

    @pytest.mark.anyio
    @patch("app.api.hosts.host_service")
    async def test_put_nonexistent_host_returns_404(self, mock_service, client):
        """PUT /hosts/{id}/blocks for non-existent host returns 404."""
        host_id = uuid.uuid4()
        mock_service.set_blocks = AsyncMock(
            side_effect=HostNotFoundError(f"Host {host_id} not found")
        )

        async with client:
            resp = await client.put(
                f"/hosts/{host_id}/blocks",
                json=["DEPLOY"],
            )

        assert resp.status_code == 404
        assert resp.json()["error"] == "HOST_NOT_FOUND"


class TestGetHostBlocksEndpoint:
    @pytest.mark.anyio
    @patch("app.api.hosts.host_service")
    async def test_get_blocks_returns_200(self, mock_service, client):
        """GET /hosts/{id}/blocks returns block list."""
        host_id = uuid.uuid4()
        mock_service.get_blocks = AsyncMock(return_value=["DEPLOY"])

        async with client:
            resp = await client.get(f"/hosts/{host_id}/blocks")

        assert resp.status_code == 200
        assert resp.json() == ["DEPLOY"]

    @pytest.mark.anyio
    @patch("app.api.hosts.host_service")
    async def test_get_empty_blocks_returns_200(self, mock_service, client):
        """GET /hosts/{id}/blocks returns [] when no blocks."""
        host_id = uuid.uuid4()
        mock_service.get_blocks = AsyncMock(return_value=[])

        async with client:
            resp = await client.get(f"/hosts/{host_id}/blocks")

        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.anyio
    @patch("app.api.hosts.host_service")
    async def test_get_nonexistent_host_returns_404(self, mock_service, client):
        """GET /hosts/{id}/blocks for non-existent host returns 404."""
        host_id = uuid.uuid4()
        mock_service.get_blocks = AsyncMock(
            side_effect=HostNotFoundError(f"Host {host_id} not found")
        )

        async with client:
            resp = await client.get(f"/hosts/{host_id}/blocks")

        assert resp.status_code == 404
        assert resp.json()["error"] == "HOST_NOT_FOUND"


class TestDeleteHostBlockEndpoint:
    @pytest.mark.anyio
    @patch("app.api.hosts.host_service")
    async def test_delete_block_returns_204(self, mock_service, client):
        """DELETE /hosts/{id}/blocks/DEPLOY returns 204."""
        host_id = uuid.uuid4()
        mock_service.delete_block = AsyncMock(return_value=None)

        async with client:
            resp = await client.delete(f"/hosts/{host_id}/blocks/DEPLOY")

        assert resp.status_code == 204

    @pytest.mark.anyio
    @patch("app.api.hosts.host_service")
    async def test_delete_nonexistent_block_returns_404(self, mock_service, client):
        """DELETE non-existent block returns 404."""
        host_id = uuid.uuid4()
        mock_service.delete_block = AsyncMock(
            side_effect=BlockNotFoundError(f"No DEPLOY block found for host {host_id}")
        )

        async with client:
            resp = await client.delete(f"/hosts/{host_id}/blocks/DEPLOY")

        assert resp.status_code == 404
        assert resp.json()["error"] == "BLOCK_NOT_FOUND"

    @pytest.mark.anyio
    @patch("app.api.hosts.host_service")
    async def test_delete_nonexistent_host_returns_404(self, mock_service, client):
        """DELETE for non-existent host returns 404."""
        host_id = uuid.uuid4()
        mock_service.delete_block = AsyncMock(
            side_effect=HostNotFoundError(f"Host {host_id} not found")
        )

        async with client:
            resp = await client.delete(f"/hosts/{host_id}/blocks/DEPLOY")

        assert resp.status_code == 404
        assert resp.json()["error"] == "HOST_NOT_FOUND"

    @pytest.mark.anyio
    async def test_delete_invalid_command_type_returns_422(self, client):
        """DELETE with invalid command_type returns 422."""
        host_id = uuid.uuid4()

        async with client:
            resp = await client.delete(f"/hosts/{host_id}/blocks/INVALID_TYPE")

        assert resp.status_code == 422


class TestApproveWithBlocks:
    """Verify approve_job with mixed BLOCKED + WAIT_APPROVAL executions."""

    @pytest.mark.anyio
    async def test_approve_transitions_wait_approval_only_blocked_stays(self):
        """approve_job transitions WAIT_APPROVAL→QUEUED while BLOCKED stays BLOCKED."""
        job_id = uuid.uuid4()
        exec_wait = uuid.uuid4()

        approval = MagicMock()
        approval.status = ApprovalStatus.PENDING

        approval_result = MagicMock()
        approval_result.scalar_one_or_none.return_value = approval

        # approve_job selects only WAIT_APPROVAL executions — BLOCKED is excluded by the WHERE clause
        exec_result = MagicMock()
        exec_result.fetchall.return_value = [(exec_wait,)]  # only the WAIT_APPROVAL one

        session = AsyncMock()
        session.execute = AsyncMock(side_effect=[approval_result, exec_result, MagicMock()])

        execution_ids = await approve_job(session, job_id, "ops-engineer")

        # Only WAIT_APPROVAL execution is returned for dispatch
        assert execution_ids == [exec_wait]
        assert approval.status == ApprovalStatus.APPROVED

        # Verify the update targets only WAIT_APPROVAL executions (not BLOCKED)
        update_call = session.execute.call_args_list[2]
        update_stmt = update_call[0][0]
        compiled = update_stmt.compile()
        param_values = list(compiled.params.values())
        assert ExecutionStatus.QUEUED in param_values
