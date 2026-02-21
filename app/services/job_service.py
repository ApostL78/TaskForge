import logging
import uuid

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.config import settings
from app.models.enums import ExecutionStatus
from app.models.execution import Execution
from app.models.host import Host
from app.models.job import Job
from app.schemas.job import JobCreateSchema

logger = logging.getLogger(__name__)

# Read at import time; patch "app.services.job_service.BATCH_SIZE" in tests
BATCH_SIZE = settings.batch_size


async def create_job(
    session: AsyncSession, data: JobCreateSchema
) -> tuple[uuid.UUID, bool, list[uuid.UUID]]:
    # Idempotent job insert via ON CONFLICT DO NOTHING
    stmt = pg_insert(Job).values(
        external_id=data.external_id,
        command_type=data.command_type,
        payload=data.payload,
        requires_approval=False,
    ).on_conflict_do_nothing(index_elements=["external_id"]).returning(Job.id)

    result = await session.execute(stmt)
    row = result.fetchone()

    if row is None:
        # Duplicate external_id -- fetch existing job
        existing = await session.execute(
            select(Job.id).where(Job.external_id == data.external_id)
        )
        job_id = existing.scalar_one()
        logger.info("Duplicate job external_id=%s, returning existing job_id=%s", data.external_id, job_id)
        return job_id, False, []

    job_id = row[0]
    logger.info("Created new job external_id=%s, job_id=%s", data.external_id, job_id)

    # Resolve hosts -- skip non-existent
    host_result = await session.execute(
        select(Host.id).where(Host.id.in_(data.host_ids))
    )
    resolved_host_ids = [r[0] for r in host_result.fetchall()]
    logger.info("Resolved %d/%d hosts for job %s", len(resolved_host_ids), len(data.host_ids), job_id)

    if not resolved_host_ids:
        return job_id, True, []

    # Batch insert executions; attempt=0 overrides model server_default=1
    execution_records = [
        {
            "id": uuid.uuid4(),
            "job_id": job_id,
            "host_id": host_id,
            "status": ExecutionStatus.QUEUED,
            "attempt": 0,
            "max_retries": settings.max_retries,
            "timeout_seconds": settings.default_timeout_seconds,
        }
        for host_id in resolved_host_ids
    ]

    queued_ids = [rec["id"] for rec in execution_records]
    for i in range(0, len(execution_records), BATCH_SIZE):
        batch = execution_records[i : i + BATCH_SIZE]
        await session.execute(insert(Execution).values(batch))

    await session.flush()
    logger.info("Created %d executions for job %s", len(queued_ids), job_id)

    return job_id, True, queued_ids
