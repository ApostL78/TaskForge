import uuid
from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.exceptions import InvalidTransitionError
from app.models.enums import (
    ALLOWED_TRANSITIONS,
    TERMINAL_STATUSES,
    CommandType,
    ExecutionStatus,
)
from app.services.execution_service import (
    PERMANENT_STATUS_CODES,
    RETRYABLE_STATUS_CODES,
    _extract_error_detail,
    _handle_retryable_error,
    process_execution,
    transition_to,
)


def _make_execution(status: ExecutionStatus) -> MagicMock:
    execution = MagicMock()
    execution.status = status
    return execution


def _make_full_execution(
    status: ExecutionStatus = ExecutionStatus.QUEUED,
    attempt: int = 0,
    max_retries: int = 3,
    timeout_seconds: int = 300,
) -> MagicMock:
    execution = MagicMock()
    execution.id = uuid.uuid4()
    execution.host_id = uuid.uuid4()
    execution.status = status
    execution.attempt = attempt
    execution.max_retries = max_retries
    execution.timeout_seconds = timeout_seconds
    execution.error_message = None
    execution.started_at = None
    execution.completed_at = None
    execution.job = MagicMock()
    execution.job.command_type = CommandType.DEPLOY
    execution.job.payload = {"version": "2.1.0"}
    return execution


@pytest.fixture
def mock_session() -> MagicMock:
    return MagicMock()


@pytest.fixture
def mock_execution() -> MagicMock:
    return _make_full_execution()


def _setup_session_returns_execution(mock_session: MagicMock, execution: MagicMock) -> None:
    mock_session.execute.return_value.scalar_one_or_none.return_value = execution


class TestTransitionTo:
    @pytest.mark.parametrize("terminal_status", list(TERMINAL_STATUSES))
    def test_terminal_status_cannot_transition(self, terminal_status: ExecutionStatus):
        exe = _make_execution(terminal_status)
        for target in ExecutionStatus:
            if target == terminal_status:
                continue
            with pytest.raises(InvalidTransitionError):
                transition_to(exe, target)

    def test_invalid_transition_raises(self):
        exe = _make_execution(ExecutionStatus.NEW)
        with pytest.raises(InvalidTransitionError, match="Cannot transition"):
            transition_to(exe, ExecutionStatus.RUNNING)

    def test_all_allowed_transitions_work(self):
        for from_status, allowed_set in ALLOWED_TRANSITIONS.items():
            for to_status in allowed_set:
                exe = _make_execution(from_status)
                transition_to(exe, to_status)
                assert exe.status == to_status


class TestProcessExecutionSuccess:
    @patch("app.services.execution_service.httpx.post")
    def test_success_path(self, mock_post, mock_session, mock_execution):
        mock_post.return_value = MagicMock(status_code=200)
        _setup_session_returns_execution(mock_session, mock_execution)

        result = process_execution(mock_session, str(mock_execution.id))

        assert result is None
        assert mock_execution.status == ExecutionStatus.SUCCESS
        assert mock_execution.started_at is not None
        assert mock_execution.completed_at is not None
        mock_session.flush.assert_called_once()

    @patch("app.services.execution_service.httpx.post")
    def test_advisory_lock_acquired_with_correct_key(self, mock_post, mock_session, mock_execution):
        mock_post.return_value = MagicMock(status_code=200)
        _setup_session_returns_execution(mock_session, mock_execution)

        process_execution(mock_session, str(mock_execution.id))

        expected_hash = mock_execution.host_id.int % (2**63)
        lock_call = mock_session.execute.call_args_list[1]
        assert "pg_advisory_xact_lock" in lock_call[0][0].text
        assert expected_hash == lock_call[0][1]["lock_key"]

    @patch("app.services.execution_service.httpx.post")
    def test_agent_payload_contains_correct_fields(self, mock_post, mock_session, mock_execution):
        mock_post.return_value = MagicMock(status_code=200)
        _setup_session_returns_execution(mock_session, mock_execution)

        process_execution(mock_session, str(mock_execution.id))

        payload = mock_post.call_args.kwargs["json"]
        assert payload["execution_id"] == str(mock_execution.id)
        assert payload["command_type"] == mock_execution.job.command_type.value
        assert payload["host_id"] == str(mock_execution.host_id)
        assert payload["payload"] == mock_execution.job.payload


class TestProcessExecutionPermanentError:
    @pytest.mark.parametrize("status_code", sorted(PERMANENT_STATUS_CODES))
    @patch("app.services.execution_service.httpx.post")
    def test_permanent_error_fails_immediately(self, mock_post, mock_session, mock_execution, status_code):
        mock_response = MagicMock(status_code=status_code)
        mock_response.json.return_value = {"error": "bad_request", "message": "Invalid"}
        mock_post.return_value = mock_response
        _setup_session_returns_execution(mock_session, mock_execution)

        result = process_execution(mock_session, str(mock_execution.id))

        assert result is None
        assert mock_execution.status == ExecutionStatus.FAILED
        assert mock_execution.completed_at is not None
        assert f"HTTP {status_code}" in mock_execution.error_message

    @pytest.mark.parametrize("status_code", [500, 301, 204, 418])
    @patch("app.services.execution_service.httpx.post")
    def test_unexpected_status_code_fails(self, mock_post, mock_session, mock_execution, status_code):
        mock_post.return_value = MagicMock(status_code=status_code)
        _setup_session_returns_execution(mock_session, mock_execution)

        result = process_execution(mock_session, str(mock_execution.id))

        assert result is None
        assert mock_execution.status == ExecutionStatus.FAILED
        assert mock_execution.completed_at is not None
        assert f"HTTP {status_code}" in mock_execution.error_message


class TestProcessExecutionRetryable:
    @pytest.mark.parametrize("status_code", sorted(RETRYABLE_STATUS_CODES))
    @patch("app.services.execution_service.httpx.post")
    def test_retryable_http_error_returns_delay(self, mock_post, mock_session, mock_execution, status_code):
        mock_post.return_value = MagicMock(status_code=status_code)
        _setup_session_returns_execution(mock_session, mock_execution)

        result = process_execution(mock_session, str(mock_execution.id))

        assert result is not None
        assert result > 0
        assert mock_execution.attempt == 1

    @patch("app.services.execution_service.httpx.post")
    def test_connect_error_is_retryable(self, mock_post, mock_session, mock_execution):
        mock_post.side_effect = httpx.ConnectError("Connection refused")
        _setup_session_returns_execution(mock_session, mock_execution)

        result = process_execution(mock_session, str(mock_execution.id))

        assert result is not None
        assert result > 0
        assert mock_execution.attempt == 1

    @patch("app.services.execution_service.httpx.post")
    def test_transport_error_is_retryable(self, mock_post, mock_session, mock_execution):
        mock_post.side_effect = httpx.ReadError("Connection reset")
        _setup_session_returns_execution(mock_session, mock_execution)

        result = process_execution(mock_session, str(mock_execution.id))

        assert result is not None
        assert result > 0
        assert mock_execution.attempt == 1

    @patch("app.services.execution_service.httpx.post")
    def test_attempt_incremented_on_retry(self, mock_post, mock_session, mock_execution):
        mock_post.return_value = MagicMock(status_code=502)
        mock_execution.attempt = 1
        _setup_session_returns_execution(mock_session, mock_execution)

        process_execution(mock_session, str(mock_execution.id))

        assert mock_execution.attempt == 2

    @patch("app.services.execution_service.httpx.post")
    def test_max_retries_exhausted_fails(self, mock_post, mock_session, mock_execution):
        mock_post.return_value = MagicMock(status_code=502)
        mock_execution.attempt = 2
        mock_execution.max_retries = 3
        _setup_session_returns_execution(mock_session, mock_execution)

        result = process_execution(mock_session, str(mock_execution.id))

        assert result is None
        assert mock_execution.status == ExecutionStatus.FAILED
        assert "exhausted" in mock_execution.error_message.lower()


class TestProcessExecutionTimeout:
    @patch("app.services.execution_service.httpx.post")
    def test_timeout_exception_transitions_to_timeout(self, mock_post, mock_session, mock_execution):
        mock_post.side_effect = httpx.TimeoutException("Read timed out")
        _setup_session_returns_execution(mock_session, mock_execution)

        result = process_execution(mock_session, str(mock_execution.id))

        assert result is None
        assert mock_execution.status == ExecutionStatus.TIMEOUT
        assert mock_execution.completed_at is not None
        assert "timeout" in mock_execution.error_message.lower()


class TestProcessExecutionEdgeCases:
    @pytest.mark.parametrize("terminal_status", list(TERMINAL_STATUSES))
    @patch("app.services.execution_service.httpx.post")
    def test_terminal_status_skipped(self, mock_post, mock_session, terminal_status):
        execution = _make_full_execution(status=terminal_status)
        _setup_session_returns_execution(mock_session, execution)

        result = process_execution(mock_session, str(execution.id))

        assert result is None
        mock_post.assert_not_called()
        assert mock_session.execute.call_count == 1

    @patch("app.services.execution_service.httpx.post")
    def test_running_status_skips_transition(self, mock_post, mock_session):
        """Redelivered task with RUNNING status skips QUEUED->RUNNING, proceeds."""
        execution = _make_full_execution(status=ExecutionStatus.RUNNING)
        original_started_at = MagicMock()
        execution.started_at = original_started_at
        mock_post.return_value = MagicMock(status_code=200)
        _setup_session_returns_execution(mock_session, execution)

        result = process_execution(mock_session, str(execution.id))

        assert result is None
        assert execution.status == ExecutionStatus.SUCCESS
        assert execution.started_at is original_started_at

    def test_execution_not_found(self, mock_session):
        mock_session.execute.return_value.scalar_one_or_none.return_value = None

        result = process_execution(mock_session, str(uuid.uuid4()))

        assert result is None


class TestHandleRetryableError:
    def test_retry_returns_delay(self):
        execution = _make_full_execution(attempt=0, max_retries=3)
        delay = _handle_retryable_error(execution, "test error")
        assert delay is not None
        assert delay > 0
        assert execution.attempt == 1

    def test_exhaustion_returns_none(self):
        execution = _make_full_execution(status=ExecutionStatus.RUNNING, attempt=2, max_retries=3)
        delay = _handle_retryable_error(execution, "test error")
        assert delay is None
        assert execution.status == ExecutionStatus.FAILED

    def test_backoff_formula(self):
        execution = _make_full_execution(attempt=0, max_retries=5)
        delay = _handle_retryable_error(execution, "err")
        assert 4.0 <= delay <= 5.0

    def test_backoff_capped_at_60(self):
        execution = _make_full_execution(attempt=4, max_retries=10)
        delay = _handle_retryable_error(execution, "err")
        assert 60.0 <= delay <= 61.0


class TestExtractErrorDetail:
    def test_json_response_with_message(self):
        resp = MagicMock()
        resp.json.return_value = {"message": "Bad request"}
        assert _extract_error_detail(resp) == "Bad request"

    def test_json_response_with_error_key(self):
        resp = MagicMock()
        resp.json.return_value = {"error": "validation_error"}
        assert _extract_error_detail(resp) == "validation_error"

    def test_non_json_response(self):
        resp = MagicMock()
        resp.json.side_effect = ValueError("not json")
        resp.text = "Internal Server Error"
        assert _extract_error_detail(resp) == "Internal Server Error"

    def test_empty_response(self):
        resp = MagicMock()
        resp.json.side_effect = ValueError("not json")
        resp.text = ""
        assert _extract_error_detail(resp) == "No response body"
