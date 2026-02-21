from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()


@router.post("/jobs", status_code=501)
async def create_job():
    return JSONResponse(
        status_code=501,
        content={"error": "NOT_IMPLEMENTED", "message": "Webhook job creation not yet implemented"},
    )
