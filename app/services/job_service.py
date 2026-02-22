import logging
import uuid

from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.config import settings
from app.exceptions import JobNotFoundError
from app.models.approval import Approval
from app.models.enums import ApprovalStatus, ExecutionStatus
from app.models.execution import Execution
from app.models.host import Host
from app.models.host_block import HostBlock
from app.models.job import Job
from app.schemas.execution import ExecutionResponseSchema
from app.schemas.job import JobCreateSchema

logger = logging.getLogger(__name__)

# Read at import time; patch "app.services.job_service.BATCH_SIZE" in tests
BATCH_SIZE = settings.batch_size


async def create_job(
    session: AsyncSession, data: JobCreateSchema
) -> tuple[uuid.UUID, bool, list[uuid.UUID]]:
    requires_approval = data.command_type.value in settings.approval_required_commands

    # Idempotent job insert via ON CONFLICT DO NOTHING
    stmt = pg_insert(Job).values(
        external_id=data.external_id,
        command_type=data.command_type,
        payload=data.payload,
        requires_approval=requires_approval,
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
        if requires_approval:
            await session.execute(
                insert(Approval).values(job_id=job_id, status=ApprovalStatus.PENDING)
            )
            await session.flush()
            logger.info("Created Approval (no hosts resolved) for job %s", job_id)
        return job_id, True, []

    # Query blocked hosts for this command type
    blocked_result = await session.execute(
        select(HostBlock.host_id)
        .where(HostBlock.host_id.in_(resolved_host_ids))
        .where(HostBlock.command_type == data.command_type)
    )
    blocked_host_ids = {r[0] for r in blocked_result.fetchall()}

    if blocked_host_ids:
        logger.info(
            "Found %d blocked hosts for command_type=%s job=%s",
            len(blocked_host_ids), data.command_type.value, job_id,
        )

    # Build execution records with per-host status
    execution_records = []
    queued_ids = []

    for host_id in resolved_host_ids:
        exec_id = uuid.uuid4()

        if host_id in blocked_host_ids:
            status = ExecutionStatus.BLOCKED
        elif requires_approval:
            status = ExecutionStatus.WAIT_APPROVAL
        else:
            status = ExecutionStatus.QUEUED
            queued_ids.append(exec_id)

        execution_records.append({
            "id": exec_id,
            "job_id": job_id,
            "host_id": host_id,
            "status": status,
            "attempt": 0,
            "max_retries": settings.max_retries,
            "timeout_seconds": settings.default_timeout_seconds,
        })

    for i in range(0, len(execution_records), BATCH_SIZE):
        batch = execution_records[i : i + BATCH_SIZE]
        await session.execute(insert(Execution).values(batch))

    blocked_count = len(blocked_host_ids)

    if requires_approval:
        await session.execute(
            insert(Approval).values(job_id=job_id, status=ApprovalStatus.PENDING)
        )
        await session.flush()
        wait_count = len(execution_records) - blocked_count
        logger.info(
            "Created %d WAIT_APPROVAL + %d BLOCKED executions + Approval for job %s",
            wait_count, blocked_count, job_id,
        )
        return job_id, True, []

    await session.flush()
    logger.info(
        "Created %d QUEUED + %d BLOCKED executions for job %s",
        len(queued_ids), blocked_count, job_id,
    )
    return job_id, True, queued_ids


def _compute_overall_status(counts: dict[str, int]) -> str:
    if not counts:
        return "NEW"

    if counts.get("RUNNING", 0) > 0:
        return "RUNNING"
    if counts.get("QUEUED", 0) > 0:
        return "QUEUED"
    if counts.get("WAIT_APPROVAL", 0) > 0:
        return "WAIT_APPROVAL"
    if counts.get("NEW", 0) > 0:
        return "NEW"

    if counts.get("FAILED", 0) > 0 or counts.get("TIMEOUT", 0) > 0:
        return "FAILED"
    if counts.get("SUCCESS", 0) > 0:
        return "SUCCESS"
    if counts.get("CANCELLED", 0) > 0:
        return "CANCELLED"
    if counts.get("BLOCKED", 0) > 0:
        return "BLOCKED"

    raise ValueError(f"Unexpected execution status combination: {counts}")


async def get_job_status(session: AsyncSession, job_id: uuid.UUID) -> dict:
    job_result = await session.execute(
        select(Job.id, Job.external_id, Job.command_type, Job.created_at)
        .where(Job.id == job_id)
    )
    job = job_result.one_or_none()
    if job is None:
        raise JobNotFoundError(f"Job {job_id} not found")

    agg_result = await session.execute(
        select(Execution.status, func.count())
        .where(Execution.job_id == job_id)
        .group_by(Execution.status)
    )
    counts = {row[0].value: row[1] for row in agg_result.fetchall()}

    overall_status = _compute_overall_status(counts)
    logger.info("get_job_status job_id=%s status=%s", job_id, overall_status)

    return {
        "id": job.id,
        "external_id": job.external_id,
        "command_type": job.command_type,
        "status": overall_status,
        "execution_counts": counts,
        "created_at": job.created_at,
    }


async def get_job_executions(
    session: AsyncSession,
    job_id: uuid.UUID,
    status: ExecutionStatus | None = None,
    page: int = 1,
    size: int = 20,
) -> dict:
    count_query = select(func.count()).select_from(Execution).where(Execution.job_id == job_id)
    items_query = select(Execution).where(Execution.job_id == job_id)

    if status is not None:
        count_query = count_query.where(Execution.status == status)
        items_query = items_query.where(Execution.status == status)

    total = (await session.execute(count_query)).scalar()

    # Only check job existence when count is 0 (saves a round-trip in common case)
    if total == 0:
        job_exists = await session.execute(select(Job.id).where(Job.id == job_id))
        if job_exists.scalar_one_or_none() is None:
            raise JobNotFoundError(f"Job {job_id} not found")
        logger.info(
            "get_job_executions job_id=%s status_filter=%s total=0 page=%d",
            job_id, status, page,
        )
        return {"items": [], "total": 0, "page": page, "size": size}

    offset = (page - 1) * size
    items_result = await session.execute(
        items_query
        .order_by(Execution.created_at)
        .offset(offset)
        .limit(size)
    )
    items = items_result.scalars().all()

    logger.info(
        "get_job_executions job_id=%s status_filter=%s total=%d page=%d",
        job_id, status, total, page,
    )

    return {
        "items": [
            ExecutionResponseSchema.model_validate(ex).model_dump(mode="json")
            for ex in items
        ],
        "total": total,
        "page": page,
        "size": size,
    }
