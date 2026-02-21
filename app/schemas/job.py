import uuid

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
