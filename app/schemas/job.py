import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import CommandType


class JobCreateSchema(BaseModel):
    external_id: str = Field(..., min_length=1, max_length=255)
    command_type: CommandType
    # Duplicate UUIDs are deduplicated by DB SELECT IN; no schema-level dedup needed
    host_ids: list[uuid.UUID] = Field(..., min_length=1)
    payload: dict = Field(default_factory=dict)


class JobCreateResponseSchema(BaseModel):
    job_id: uuid.UUID


class JobStatusResponseSchema(BaseModel):
    id: uuid.UUID
    external_id: str
    command_type: CommandType
    status: str
    execution_counts: dict[str, int]
    created_at: datetime

    model_config = {"from_attributes": True}
