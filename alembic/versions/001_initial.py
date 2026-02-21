"""Initial schema — 5 tables, 3 ENUMs, indexes and constraints

Revision ID: 001_initial
Revises:
Create Date: 2026-02-21
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID

revision: str = "001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

commandtype = PgEnum(
    "PING", "RESTART_SERVICE", "DEPLOY", "RUN_SCRIPT",
    name="commandtype",
    create_type=False,
)
executionstatus = PgEnum(
    "NEW", "WAIT_APPROVAL", "QUEUED", "RUNNING",
    "SUCCESS", "FAILED", "TIMEOUT", "BLOCKED", "CANCELLED",
    name="executionstatus",
    create_type=False,
)
approvalstatus = PgEnum(
    "PENDING", "APPROVED", "REJECTED",
    name="approvalstatus",
    create_type=False,
)


def upgrade() -> None:
    # Create ENUM types (idempotent via exception handling for asyncpg compatibility)
    op.execute(sa.text("""
        DO $$ BEGIN
            CREATE TYPE commandtype AS ENUM ('PING', 'RESTART_SERVICE', 'DEPLOY', 'RUN_SCRIPT');
        EXCEPTION WHEN duplicate_object THEN null;
        END $$;
    """))
    op.execute(sa.text("""
        DO $$ BEGIN
            CREATE TYPE executionstatus AS ENUM ('NEW', 'WAIT_APPROVAL', 'QUEUED', 'RUNNING', 'SUCCESS', 'FAILED', 'TIMEOUT', 'BLOCKED', 'CANCELLED');
        EXCEPTION WHEN duplicate_object THEN null;
        END $$;
    """))
    op.execute(sa.text("""
        DO $$ BEGIN
            CREATE TYPE approvalstatus AS ENUM ('PENDING', 'APPROVED', 'REJECTED');
        EXCEPTION WHEN duplicate_object THEN null;
        END $$;
    """))

    # --- jobs ---
    op.create_table(
        "jobs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("command_type", commandtype, nullable=False),
        sa.Column("payload", JSONB, server_default="{}"),
        sa.Column("requires_approval", sa.Boolean(), server_default="false"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_unique_constraint("uq_jobs_external_id", "jobs", ["external_id"])

    # --- hosts ---
    op.create_table(
        "hosts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("ip_address", INET, nullable=True),
        sa.Column("tags", JSONB, server_default="{}"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index(
        "idx_hosts_tags", "hosts", ["tags"],
        postgresql_using="gin", postgresql_ops={"tags": "jsonb_path_ops"},
    )

    # --- executions ---
    op.create_table(
        "executions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("job_id", UUID(as_uuid=True), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("host_id", UUID(as_uuid=True), sa.ForeignKey("hosts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", executionstatus, server_default="NEW"),
        sa.Column("attempt", sa.Integer(), server_default="1"),
        sa.Column("max_retries", sa.Integer(), server_default="3"),
        sa.Column("timeout_seconds", sa.Integer(), server_default="300"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_unique_constraint("uq_executions_job_host", "executions", ["job_id", "host_id"])
    op.create_index("idx_executions_job_status", "executions", ["job_id", "status", "created_at"])

    # --- host_blocks ---
    op.create_table(
        "host_blocks",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("host_id", UUID(as_uuid=True), sa.ForeignKey("hosts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command_type", commandtype, nullable=False),
        sa.Column("reason", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_unique_constraint("uq_host_blocks_host_command", "host_blocks", ["host_id", "command_type"])

    # --- approvals ---
    op.create_table(
        "approvals",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("job_id", UUID(as_uuid=True), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("status", approvalstatus, server_default="PENDING"),
        sa.Column("decided_by", sa.String(255), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("approvals")
    op.drop_table("host_blocks")
    op.drop_table("executions")
    op.drop_table("hosts")
    op.drop_table("jobs")
    op.execute(sa.text("DROP TYPE IF EXISTS approvalstatus"))
    op.execute(sa.text("DROP TYPE IF EXISTS executionstatus"))
    op.execute(sa.text("DROP TYPE IF EXISTS commandtype"))
