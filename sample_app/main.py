"""Minimal FastAPI application for the ECS Express Mode CDK reference.

Endpoints:
    GET /ping  - health check target for the Express Mode managed ALB
    GET /      - service metadata
    GET /load  - burns CPU for a bounded interval, to demonstrate scaling
"""

import os
import socket
import time
from datetime import datetime, timezone

from fastapi import FastAPI, Query

app = FastAPI(title="ecs-express-mode-sample")

SERVICE_NAME = os.environ.get("SERVICE_NAME", "express-sample-service")
MAX_LOAD_SECONDS = 120


@app.get("/ping")
def ping() -> dict:
    """Health check endpoint used as the Express Mode HealthCheckPath."""
    return {"status": "healthy"}


@app.get("/")
def index() -> dict:
    """Return basic service metadata."""
    return {
        "service": SERVICE_NAME,
        "hostname": socket.gethostname(),
        "time": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/load")
def load(seconds: int = Query(default=30, ge=1, le=MAX_LOAD_SECONDS)) -> dict:
    """Burn CPU for `seconds` seconds to drive CPU-based auto scaling.

    Declared as a sync endpoint so FastAPI runs it in a worker thread and the
    event loop (and /ping health checks) stay responsive while CPU burns.
    """
    started = time.monotonic()
    value = 0
    while time.monotonic() - started < seconds:
        value = (value + 1) % 1_000_000_007
    return {"burned_seconds": seconds, "hostname": socket.gethostname()}
