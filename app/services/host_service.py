import logging
import uuid

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import BlockNotFoundError, HostNotFoundError
from app.models.enums import CommandType
from app.models.host import Host
from app.models.host_block import HostBlock

logger = logging.getLogger(__name__)


async def _verify_host_exists(session: AsyncSession, host_id: uuid.UUID) -> None:
    """Raise HostNotFoundError if host does not exist."""
    result = await session.execute(select(Host.id).where(Host.id == host_id))
    if result.scalar_one_or_none() is None:
        raise HostNotFoundError(f"Host {host_id} not found")


async def set_blocks(
    session: AsyncSession, host_id: uuid.UUID, command_types: list[CommandType]
) -> list[str]:
    """Replace all blocks for a host with the given command types."""
    await _verify_host_exists(session, host_id)

    await session.execute(
        delete(HostBlock).where(HostBlock.host_id == host_id)
    )

    unique_types = list(dict.fromkeys(command_types))

    if unique_types:
        values = [
            {"host_id": host_id, "command_type": ct}
            for ct in unique_types
        ]
        await session.execute(insert(HostBlock).values(values))

    await session.flush()
    result = sorted(ct.value for ct in unique_types)
    logger.info("Set %d blocks for host %s: %s", len(unique_types), host_id, result)
    return result


async def get_blocks(
    session: AsyncSession, host_id: uuid.UUID
) -> list[str]:
    """Return sorted list of blocked command type names for a host."""
    await _verify_host_exists(session, host_id)

    result = await session.execute(
        select(HostBlock.command_type)
        .where(HostBlock.host_id == host_id)
        .order_by(HostBlock.command_type)
    )
    return [row[0].value for row in result.fetchall()]


async def delete_block(
    session: AsyncSession, host_id: uuid.UUID, command_type: CommandType
) -> None:
    await _verify_host_exists(session, host_id)

    result = await session.execute(
        delete(HostBlock)
        .where(HostBlock.host_id == host_id)
        .where(HostBlock.command_type == command_type)
        .returning(HostBlock.id)
    )
    if result.fetchone() is None:
        raise BlockNotFoundError(
            f"No {command_type.value} block found for host {host_id}"
        )

    await session.flush()
    logger.info("Deleted %s block for host %s", command_type.value, host_id)
