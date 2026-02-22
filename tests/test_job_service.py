import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models.enums import CommandType
from app.schemas.job import JobCreateSchema
from app.services.job_service import create_job


def _make_schema(**kwargs):
    defaults = {
        "external_id": "ping-42",
        "command_type": CommandType.PING,
        "host_ids": [uuid.uuid4()],
        "payload": {"version": "2.1.0"},
    }
    defaults.update(kwargs)
    return JobCreateSchema(**defaults)


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.execute = AsyncMock()
    session.flush = AsyncMock()
    return session


class TestCreateJobIdempotency:

    @pytest.mark.anyio
    async def test_new_job_returns_is_new_true(self, mock_session):
        job_id = uuid.uuid4()
        host_id = uuid.uuid4()
        schema = _make_schema(host_ids=[host_id])

        # pg_insert RETURNING returns the new row
        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        # Host resolution returns the host
        host_result = MagicMock()
        host_result.fetchall.return_value = [(host_id,)]

        # Block query result (no blocks)
        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = []

        # Batch insert result
        batch_result = MagicMock()

        mock_session.execute = AsyncMock(
            side_effect=[insert_result, host_result, blocked_result, batch_result]
        )

        result_id, is_new, queued_ids = await create_job(mock_session, schema)

        assert result_id == job_id
        assert is_new is True
        assert len(queued_ids) == 1

    @pytest.mark.anyio
    async def test_duplicate_job_returns_is_new_false(self, mock_session):
        existing_job_id = uuid.uuid4()
        schema = _make_schema()

        # pg_insert RETURNING returns None (conflict)
        insert_result = MagicMock()
        insert_result.fetchone.return_value = None

        # SELECT existing job
        select_result = MagicMock()
        select_result.scalar_one.return_value = existing_job_id

        mock_session.execute = AsyncMock(
            side_effect=[insert_result, select_result]
        )

        result_id, is_new, queued_ids = await create_job(mock_session, schema)

        assert result_id == existing_job_id
        assert is_new is False
        assert queued_ids == []


class TestHostResolution:

    @pytest.mark.anyio
    async def test_nonexistent_hosts_skipped(self, mock_session):
        job_id = uuid.uuid4()
        existing_host = uuid.uuid4()
        missing_host = uuid.uuid4()
        schema = _make_schema(host_ids=[existing_host, missing_host])

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        # Only one host resolved
        host_result = MagicMock()
        host_result.fetchall.return_value = [(existing_host,)]

        # Block query result (no blocks)
        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = []

        batch_result = MagicMock()

        mock_session.execute = AsyncMock(
            side_effect=[insert_result, host_result, blocked_result, batch_result]
        )

        result_id, is_new, queued_ids = await create_job(mock_session, schema)

        assert is_new is True
        assert len(queued_ids) == 1

    @pytest.mark.anyio
    async def test_all_hosts_missing_returns_empty_queued(self, mock_session):
        job_id = uuid.uuid4()
        schema = _make_schema(host_ids=[uuid.uuid4()])

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        # No hosts resolved
        host_result = MagicMock()
        host_result.fetchall.return_value = []

        mock_session.execute = AsyncMock(
            side_effect=[insert_result, host_result]
        )

        result_id, is_new, queued_ids = await create_job(mock_session, schema)

        assert is_new is True
        assert queued_ids == []
        mock_session.flush.assert_not_awaited()


class TestBatchExecution:

    @pytest.mark.anyio
    async def test_batch_insert_multiple_hosts(self, mock_session):
        job_id = uuid.uuid4()
        host_ids = [uuid.uuid4() for _ in range(5)]
        schema = _make_schema(host_ids=host_ids)

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        host_result = MagicMock()
        host_result.fetchall.return_value = [(hid,) for hid in host_ids]

        # Block query result (no blocks)
        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = []

        batch_result = MagicMock()

        mock_session.execute = AsyncMock(
            side_effect=[insert_result, host_result, blocked_result, batch_result]
        )

        result_id, is_new, queued_ids = await create_job(mock_session, schema)

        assert len(queued_ids) == 5
        assert is_new is True

    @pytest.mark.anyio
    @patch("app.services.job_service.BATCH_SIZE", 2)
    async def test_batch_chunking(self, mock_session):
        """Verify that large host lists are chunked into batches."""
        job_id = uuid.uuid4()
        host_ids = [uuid.uuid4() for _ in range(5)]
        schema = _make_schema(host_ids=host_ids)

        insert_result = MagicMock()
        insert_result.fetchone.return_value = (job_id,)

        host_result = MagicMock()
        host_result.fetchall.return_value = [(hid,) for hid in host_ids]

        # Block query result (no blocks)
        blocked_result = MagicMock()
        blocked_result.fetchall.return_value = []

        batch_results = [MagicMock() for _ in range(3)]  # ceil(5/2) = 3 batches

        mock_session.execute = AsyncMock(
            side_effect=[insert_result, host_result, blocked_result] + batch_results
        )

        result_id, is_new, queued_ids = await create_job(mock_session, schema)

        assert len(queued_ids) == 5
        # 1 insert + 1 host select + 1 block query + 3 batch inserts = 6 calls
        assert mock_session.execute.await_count == 6
