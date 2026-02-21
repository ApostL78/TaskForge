from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()

_NOT_IMPL = {"error": "NOT_IMPLEMENTED", "message": "Not yet implemented"}


@router.get("/{job_id}", status_code=501)
async def get_job(job_id: str):
    return JSONResponse(status_code=501, content=_NOT_IMPL)


@router.get("/{job_id}/executions", status_code=501)
async def get_job_executions(job_id: str):
    return JSONResponse(status_code=501, content=_NOT_IMPL)


@router.post("/{job_id}/approve", status_code=501)
async def approve_job(job_id: str):
    return JSONResponse(status_code=501, content=_NOT_IMPL)


@router.post("/{job_id}/reject", status_code=501)
async def reject_job(job_id: str):
    return JSONResponse(status_code=501, content=_NOT_IMPL)
