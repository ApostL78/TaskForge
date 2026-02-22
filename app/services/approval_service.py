import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ApprovalAlreadyDecidedError, JobNotFoundError
from app.models.approval import Approval
from app.models.enums import ApprovalStatus, ExecutionStatus
from app.models.execution import Execution

logger = logging.getLogger(__name__)


async def _get_pending_approval(
    session: AsyncSession, job_id: uuid.UUID, decided_by: str
) -> Approval:
    """Fetch the PENDING approval for a job with FOR UPDATE lock.

    Validates that the approval exists and has not already been decided.
    Stamps decided_by and decided_at on the returned record (caller sets status).

    Uses select_for_update() to prevent concurrent approve/reject race conditions.
    """
    result = await session.execute(
        select(Approval)
        .where(Approval.job_id == job_id)
        .with_for_update()
    )
    approval = result.scalar_one_or_none()

    if approval is None:
        raise JobNotFoundError(f"No approval found for job {job_id}")

    if approval.status != ApprovalStatus.PENDING:
        raise ApprovalAlreadyDecidedError(
            f"Approval for job {job_id} already {approval.status.value}"
        )

    approval.decided_by = decided_by
    approval.decided_at = datetime.now(timezone.utc).replace(tzinfo=None)
    return approval


async def approve_job(
    session: AsyncSession, job_id: uuid.UUID, decided_by: str
) -> list[uuid.UUID]:
    """Approve a job: transition Approval to APPROVED, all WAIT_APPROVAL executions to QUEUED.

    Returns list of execution IDs for Celery dispatch (caller dispatches AFTER commit).
    """
    approval = await _get_pending_approval(session, job_id, decided_by)
    approval.status = ApprovalStatus.APPROVED

    exec_result = await session.execute(
        select(Execution.id)
        .where(Execution.job_id == job_id)
        .where(Execution.status == ExecutionStatus.WAIT_APPROVAL)
    )
    execution_ids = [row[0] for row in exec_result.fetchall()]

    if execution_ids:
        await session.execute(
            update(Execution)
            .where(Execution.id.in_(execution_ids))
            .values(status=ExecutionStatus.QUEUED)
        )

    logger.info(
        "Approved job %s by %s, transitioned %d executions to QUEUED",
        job_id, decided_by, len(execution_ids),
    )
    return execution_ids


async def reject_job(
    session: AsyncSession, job_id: uuid.UUID, decided_by: str
) -> None:
    """Reject a job: transition Approval to REJECTED, all WAIT_APPROVAL executions to CANCELLED."""
    approval = await _get_pending_approval(session, job_id, decided_by)
    approval.status = ApprovalStatus.REJECTED

    await session.execute(
        update(Execution)
        .where(Execution.job_id == job_id)
        .where(Execution.status == ExecutionStatus.WAIT_APPROVAL)
        .values(status=ExecutionStatus.CANCELLED)
    )

    logger.info("Rejected job %s by %s", job_id, decided_by)
