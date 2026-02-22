from pydantic import BaseModel, Field


class ApprovalRequestSchema(BaseModel):
    decided_by: str = Field(..., min_length=1, max_length=255)


class ApproveResponseSchema(BaseModel):
    status: str
    executions_queued: int


class RejectResponseSchema(BaseModel):
    status: str
