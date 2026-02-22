import uuid

from fastapi import APIRouter, Body, Depends
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.enums import CommandType
from app.services import host_service

router = APIRouter()


@router.put("/{host_id}/blocks")
async def set_host_blocks(
    host_id: uuid.UUID,
    command_types: list[CommandType] = Body(...),
    session: AsyncSession = Depends(get_session),
) -> list[str]:
    async with session.begin():
        return await host_service.set_blocks(session, host_id, command_types)


@router.get("/{host_id}/blocks")
async def get_host_blocks(
    host_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> list[str]:
    async with session.begin():
        return await host_service.get_blocks(session, host_id)


@router.delete("/{host_id}/blocks/{command_type}", status_code=204)
async def delete_host_block(
    host_id: uuid.UUID,
    command_type: CommandType,
    session: AsyncSession = Depends(get_session),
) -> Response:
    async with session.begin():
        await host_service.delete_block(session, host_id, command_type)
    return Response(status_code=204)
