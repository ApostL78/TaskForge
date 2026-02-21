from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()

_NOT_IMPL = {"error": "NOT_IMPLEMENTED", "message": "Not yet implemented"}


@router.put("/{host_id}/blocks", status_code=501)
async def set_host_blocks(host_id: str):
    return JSONResponse(status_code=501, content=_NOT_IMPL)


@router.get("/{host_id}/blocks", status_code=501)
async def get_host_blocks(host_id: str):
    return JSONResponse(status_code=501, content=_NOT_IMPL)


@router.delete("/{host_id}/blocks/{command_type}", status_code=501)
async def delete_host_block(host_id: str, command_type: str):
    return JSONResponse(status_code=501, content=_NOT_IMPL)
