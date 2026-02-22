import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.enums import ExecutionStatus
from app.schemas.execution import PaginatedExecutionResponseSchema
from app.schemas.job import JobStatusResponseSchema
from app.services import job_service

router = APIRouter()

_NOT_IMPL = {"error": "NOT_IMPLEMENTED", "message": "Not yet implemented"}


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


@router.post("/{job_id}/approve", status_code=501)
async def approve_job(job_id: uuid.UUID):
    return JSONResponse(status_code=501, content=_NOT_IMPL)


@router.post("/{job_id}/reject", status_code=501)
async def reject_job(job_id: uuid.UUID):
    return JSONResponse(status_code=501, content=_NOT_IMPL)
