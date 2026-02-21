import uuid
from typing import Optional

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import CommandType


class HostBlock(BaseModel):
    __tablename__ = "host_blocks"
    __table_args__ = (
        UniqueConstraint("host_id", "command_type", name="uq_host_blocks_host_command"),
    )

    host_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("hosts.id", ondelete="CASCADE"),
        nullable=False,
    )
    command_type: Mapped[CommandType] = mapped_column(
        PgEnum(CommandType, name="commandtype", create_type=False),
        nullable=False,
    )
    reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    host = relationship("Host", back_populates="blocks")
