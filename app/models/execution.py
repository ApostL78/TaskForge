import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import ExecutionStatus


class Execution(BaseModel):
    __tablename__ = "executions"
    __table_args__ = (
        UniqueConstraint("job_id", "host_id", name="uq_executions_job_host"),
        Index("idx_executions_job_status", "job_id", "status", "created_at"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    host_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("hosts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[ExecutionStatus] = mapped_column(
        PgEnum(ExecutionStatus, name="executionstatus", create_type=False),
        server_default="NEW",
    )
    attempt: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    max_retries: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=300, server_default="300")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    job = relationship("Job", back_populates="executions")
    host = relationship("Host", back_populates="executions")
