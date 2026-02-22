import logging
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.enums import ExecutionStatus
from app.schemas.approval import ApprovalRequestSchema, ApproveResponseSchema, RejectResponseSchema
from app.schemas.execution import PaginatedExecutionResponseSchema
from app.schemas.job import JobStatusResponseSchema
from app.services import approval_service, job_service
from app.workers.tasks import execute_on_host

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{job_id}", response_model=JobStatusResponseSchema)
async def get_job(
    job_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    return await job_service.get_job_status(session, job_id)


@router.get("/{job_id}/executions", response_model=PaginatedExecutionResponseSchema)
async def get_job_executions(
    job_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    status: ExecutionStatus | None = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    return await job_service.get_job_executions(session, job_id, status, page, size)


@router.post("/{job_id}/approve", response_model=ApproveResponseSchema)
async def approve_job(
    job_id: uuid.UUID,
    body: ApprovalRequestSchema,
    session: AsyncSession = Depends(get_session),
):
    async with session.begin():
        execution_ids = await approval_service.approve_job(session, job_id, body.decided_by)

    # Dispatch Celery tasks AFTER commit.
    # NOTE: If Redis is unavailable here, executions are QUEUED in DB but orphaned
    # without Celery tasks. A periodic reaper/reconciliation job would catch these.
    for execution_id in execution_ids:
        execute_on_host.delay(str(execution_id))

    logger.info("Approved job %s, dispatched %d tasks", job_id, len(execution_ids))
    return {"status": "approved", "executions_queued": len(execution_ids)}


@router.post("/{job_id}/reject", response_model=RejectResponseSchema)
async def reject_job(
    job_id: uuid.UUID,
    body: ApprovalRequestSchema,
    session: AsyncSession = Depends(get_session),
):
    async with session.begin():
        await approval_service.reject_job(session, job_id, body.decided_by)

    logger.info("Rejected job %s", job_id)
    return {"status": "rejected"}
