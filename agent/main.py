import asyncio
import dataclasses
import logging
import os
import random

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)


@dataclasses.dataclass
class AgentSettings:
    success_rate: float = 0.8
    error_rate: float = 0.1
    timeout_rate: float = 0.1
    latency_min: int = 100
    latency_max: int = 500


def load_settings() -> AgentSettings:
    s = AgentSettings(
        success_rate=float(os.environ.get("AGENT_SUCCESS_RATE", "0.8")),
        error_rate=float(os.environ.get("AGENT_ERROR_RATE", "0.1")),
        timeout_rate=float(os.environ.get("AGENT_TIMEOUT_RATE", "0.1")),
        latency_min=int(os.environ.get("AGENT_LATENCY_MIN", "100")),
        latency_max=int(os.environ.get("AGENT_LATENCY_MAX", "500")),
    )

    # Validate rates sum to 1.0 (with floating-point tolerance)
    rate_sum = s.success_rate + s.error_rate + s.timeout_rate
    if abs(rate_sum - 1.0) > 0.01:
        logger.warning(
            "Agent rates sum to %.3f (expected 1.0): SUCCESS=%.2f, ERROR=%.2f, TIMEOUT=%.2f",
            rate_sum, s.success_rate, s.error_rate, s.timeout_rate,
        )

    # Guard against invalid latency range
    if s.latency_min > s.latency_max:
        logger.warning(
            "AGENT_LATENCY_MIN (%d) > AGENT_LATENCY_MAX (%d), swapping",
            s.latency_min, s.latency_max,
        )
        s.latency_min, s.latency_max = s.latency_max, s.latency_min

    return s


settings = load_settings()

app = FastAPI(title="TaskForge Agent Simulator", version="0.1.0")


class ExecuteRequest(BaseModel):
    execution_id: str
    command_type: str
    host_id: str = ""
    payload: dict


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/execute")
async def execute(request: ExecuteRequest):
    if settings.latency_max > 0:
        delay_ms = random.randint(settings.latency_min, settings.latency_max)
        await asyncio.sleep(delay_ms / 1000.0)

    # Determine outcome using all three configured rates
    roll = random.random()

    if roll < settings.success_rate:
        return {"status": "success", "execution_id": request.execution_id}

    if roll < settings.success_rate + settings.error_rate:
        error_roll = random.random()
        if error_roll < 0.5:
            return JSONResponse(
                status_code=502,
                content={"status": "error", "message": "Temporary failure"},
            )
        if error_roll < 0.8:
            return JSONResponse(
                status_code=503,
                content={"status": "error", "message": "Service temporarily unavailable"},
            )
        return JSONResponse(
            status_code=400,
            content={"status": "error", "message": "Bad request - invalid payload"},
        )

    # Timeout simulation
    return JSONResponse(
        status_code=504,
        content={"status": "error", "message": "Gateway timeout"},
    )
