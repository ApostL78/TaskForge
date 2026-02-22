import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import ExecutionStatus


class ExecutionResponseSchema(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    host_id: uuid.UUID
    status: ExecutionStatus
    attempt: int
    max_retries: int
    timeout_seconds: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PaginatedExecutionResponseSchema(BaseModel):
    items: list[ExecutionResponseSchema]
    total: int
    page: int
    size: int
