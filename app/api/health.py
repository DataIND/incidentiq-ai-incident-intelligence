"""Liveness, readiness and metrics."""

import asyncio
import logging

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.dependencies import ContainerDep
from app.infrastructure.database import check_database
from app.infrastructure.rabbitmq import check_broker

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
async def ready(container: ContainerDep) -> JSONResponse:
    """Not ready without PostgreSQL; degraded without Redis or RabbitMQ.

    The API fails open on rate limits and recovers unpublished tasks, so losing
    either of those should not pull every instance out of the load balancer.
    """
    names = ("database", "redis", "broker")
    results = await asyncio.gather(
        asyncio.wait_for(check_database(container.engine), 3),
        asyncio.wait_for(container.redis.ping(), 3),
        asyncio.wait_for(check_broker(container.celery), 3),
        return_exceptions=True,
    )
    checks = {}
    for name, result in zip(names, results, strict=True):
        checks[name] = "error" if isinstance(result, BaseException) else "ok"
        if isinstance(result, BaseException):
            logger.warning("readiness_check_failed", extra={"check": name, "error": repr(result)})
    if checks["database"] == "error":
        status = "unavailable"
    else:
        status = "degraded" if "error" in checks.values() else "ok"
    return JSONResponse(
        {"status": status, "checks": checks}, status_code=503 if status == "unavailable" else 200
    )


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    """Scraped from inside the network; do not route it through the public load balancer."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
