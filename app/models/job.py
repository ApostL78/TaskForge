from sqlalchemy import String
from sqlalchemy.dialects.postgresql import JSONB, ENUM as PgEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import CommandType


class Job(BaseModel):
    __tablename__ = "jobs"

    external_id: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True
    )
    command_type: Mapped[CommandType] = mapped_column(
        PgEnum(CommandType, name="commandtype", create_type=False),
        nullable=False,
    )
    payload: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    requires_approval: Mapped[bool] = mapped_column(default=False, server_default="false")

    executions = relationship("Execution", back_populates="job", cascade="all, delete-orphan")
    approval = relationship("Approval", back_populates="job", uselist=False, cascade="all, delete-orphan")
