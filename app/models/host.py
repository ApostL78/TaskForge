from typing import Optional

from sqlalchemy import Index, String
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Host(BaseModel):
    __tablename__ = "hosts"
    __table_args__ = (
        Index("idx_hosts_tags", "tags", postgresql_using="gin", postgresql_ops={"tags": "jsonb_path_ops"}),
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    tags: Mapped[dict] = mapped_column(JSONB, server_default="{}")

    executions = relationship("Execution", back_populates="host")
    blocks = relationship("HostBlock", back_populates="host", cascade="all, delete-orphan")
