import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.schemas.job import JobCreateSchema
from app.services import job_service
from app.workers.tasks import execute_on_host

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/jobs",
    status_code=201,
    responses={200: {"description": "Duplicate external_id — returns existing job"}},
)
async def create_job_endpoint(
    payload: JobCreateSchema,
    session: AsyncSession = Depends(get_session),
):
    async with session.begin():
        job_id, is_new, queued_ids = await job_service.create_job(session, payload)

    # Dispatch Celery tasks AFTER commit
    for execution_id in queued_ids:
        execute_on_host.delay(str(execution_id))

    logger.info("Webhook received, job_id=%s, is_new=%s, dispatched=%d", job_id, is_new, len(queued_ids))

    status_code = 201 if is_new else 200
    return JSONResponse(status_code=status_code, content={"job_id": str(job_id)})
