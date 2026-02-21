import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api import hosts, jobs, webhook
from app.exceptions import TaskForgeError

logger = logging.getLogger(__name__)

app = FastAPI(title="TaskForge", version="0.1.0")


class CatchAllExceptionMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except Exception:
            logger.exception("Unhandled exception")
            return JSONResponse(
                status_code=500,
                content={"error": "INTERNAL_ERROR", "message": "Internal server error"},
            )


app.add_middleware(CatchAllExceptionMiddleware)


@app.exception_handler(TaskForgeError)
async def taskforge_error_handler(request: Request, exc: TaskForgeError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.error_code, "message": exc.message},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"error": "VALIDATION_ERROR", "message": str(exc)},
    )


@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    return JSONResponse(
        status_code=404,
        content={"error": "NOT_FOUND", "message": "Requested resource not found"},
    )


app.include_router(webhook.router, prefix="/webhook", tags=["webhook"])
app.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
app.include_router(hosts.router, prefix="/hosts", tags=["hosts"])


@app.get("/health")
async def health():
    return {"status": "ok"}
