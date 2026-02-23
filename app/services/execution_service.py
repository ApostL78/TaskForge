import logging
import random
import uuid
from datetime import datetime, timezone

import httpx
from sqlalchemy import select, text
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.exceptions import InvalidTransitionError
from app.models.enums import ALLOWED_TRANSITIONS, TERMINAL_STATUSES, ExecutionStatus
from app.models.execution import Execution

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {502, 503, 504}
PERMANENT_STATUS_CODES = {400, 422}

BACKOFF_BASE = 2
BACKOFF_MAX_DELAY = 60
JITTER_MAX = 1.0


def transition_to(execution: Execution, new_status: ExecutionStatus) -> None:
    """Enforce state machine. Raises InvalidTransitionError on invalid transition."""
    allowed = ALLOWED_TRANSITIONS.get(execution.status, set())
    if new_status not in allowed:
        raise InvalidTransitionError(
            f"Cannot transition from {execution.status.value} to {new_status.value}"
        )
    execution.status = new_status


def _mark_terminal(
    execution: Execution,
    status: ExecutionStatus,
    error_message: str | None = None,
) -> None:
    transition_to(execution, status)
    execution.error_message = error_message
    execution.completed_at = datetime.now(timezone.utc)


def process_execution(session: Session, execution_id: str) -> float | None:
    """
    Process a single execution within a transaction.
    Returns retry delay (float) if retry needed, None otherwise.

    MUST be called inside session.begin() -- advisory lock is transaction-scoped.
    Caller MUST handle retry dispatch AFTER commit.
    """
    execution = session.execute(
        select(Execution)
        .where(Execution.id == uuid.UUID(execution_id))
        .options(joinedload(Execution.job))
    ).scalar_one_or_none()

    if execution is None:
        logger.error("Execution not found, execution_id=%s", execution_id)
        return None

    # Skip terminal statuses (redelivery / race-condition safety)
    if execution.status in TERMINAL_STATUSES:
        logger.warning(
            "Execution already terminal, execution_id=%s status=%s",
            execution_id, execution.status.value,
        )
        return None

    host_id_hash = execution.host_id.int % (2**63)
    session.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": host_id_hash})
    logger.info(
        "Advisory lock acquired, execution_id=%s host_id=%s lock_key=%d",
        execution_id, execution.host_id, host_id_hash,
    )

    # Skip QUEUED->RUNNING if already RUNNING (retry/redelivery case)
    if execution.status == ExecutionStatus.QUEUED:
        transition_to(execution, ExecutionStatus.RUNNING)
        execution.started_at = datetime.now(timezone.utc)
        session.flush()
    elif execution.status != ExecutionStatus.RUNNING:
        logger.error(
            "Unexpected execution status, execution_id=%s status=%s",
            execution_id, execution.status.value,
        )
        return None

    return _call_agent(execution)


def _call_agent(execution: Execution) -> float | None:
    """Send execution payload to agent and classify response."""
    agent_payload = {
        "execution_id": str(execution.id),
        "command_type": execution.job.command_type.value,
        "host_id": str(execution.host_id),
        "payload": execution.job.payload or {},
    }

    execution_id = str(execution.id)

    try:
        response = httpx.post(
            f"{settings.agent_url}/execute",
            json=agent_payload,
            timeout=execution.timeout_seconds,
        )
    except httpx.TimeoutException:
        logger.warning("Agent timeout, execution_id=%s", execution_id)
        _mark_terminal(execution, ExecutionStatus.TIMEOUT, "Agent did not respond within timeout")
        return None
    except httpx.ConnectError as exc:
        logger.warning("Agent connect error, execution_id=%s error=%s", execution_id, str(exc))
        return _handle_retryable_error(execution, f"Connection error: {exc}")
    except httpx.TransportError as exc:
        logger.warning("Agent transport error, execution_id=%s error=%s", execution_id, str(exc))
        return _handle_retryable_error(execution, f"Transport error: {exc}")

    if response.status_code == 200:
        logger.info("Execution success, execution_id=%s", execution_id)
        transition_to(execution, ExecutionStatus.SUCCESS)
        execution.completed_at = datetime.now(timezone.utc)
        return None

    if response.status_code in PERMANENT_STATUS_CODES:
        error_detail = _extract_error_detail(response)
        logger.error(
            "Permanent agent error, execution_id=%s status_code=%d",
            execution_id, response.status_code,
        )
        _mark_terminal(
            execution, ExecutionStatus.FAILED,
            f"Permanent error (HTTP {response.status_code}): {error_detail}",
        )
        return None

    if response.status_code in RETRYABLE_STATUS_CODES:
        logger.warning(
            "Retryable agent error, execution_id=%s status_code=%d",
            execution_id, response.status_code,
        )
        return _handle_retryable_error(
            execution, f"Retryable error (HTTP {response.status_code})"
        )

    # Unexpected status code -- treat as permanent failure
    logger.error(
        "Unexpected agent status code, execution_id=%s status_code=%d",
        execution_id, response.status_code,
    )
    _mark_terminal(
        execution, ExecutionStatus.FAILED,
        f"Unexpected agent response (HTTP {response.status_code})",
    )
    return None


def _handle_retryable_error(execution: Execution, error_detail: str) -> float | None:
    """Increment attempt and return retry delay, or fail if retries exhausted."""
    execution.attempt += 1

    if execution.attempt >= execution.max_retries:
        logger.error(
            "Max retries exhausted, execution_id=%s attempt=%d max_retries=%d",
            execution.id, execution.attempt, execution.max_retries,
        )
        _mark_terminal(
            execution, ExecutionStatus.FAILED,
            f"Retries exhausted after {execution.attempt} attempts: {error_detail}",
        )
        return None

    delay = min(BACKOFF_BASE * (2 ** execution.attempt), BACKOFF_MAX_DELAY) + random.uniform(0, JITTER_MAX)
    logger.warning(
        "Retry scheduled, execution_id=%s attempt=%d delay=%.1f",
        execution.id, execution.attempt, delay,
    )
    execution.error_message = f"Retry {execution.attempt}/{execution.max_retries}: {error_detail}"
    return delay


def _extract_error_detail(response: httpx.Response) -> str:
    try:
        body = response.json()
        return body.get("message", body.get("error", str(body)))
    except (ValueError, KeyError, AttributeError):
        return response.text[:200] if response.text else "No response body"
