import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import ApprovalStatus


class Approval(BaseModel):
    __tablename__ = "approvals"

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    status: Mapped[ApprovalStatus] = mapped_column(
        PgEnum(ApprovalStatus, name="approvalstatus", create_type=False),
        server_default="PENDING",
    )
    decided_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    job = relationship("Job", back_populates="approval")
