"""Application startup and shutdown."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.container import Container
from app.infrastructure.telemetry import configure_tracing

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    container: Container = app.state.container
    configure_tracing(
        container.settings, service="incidentiq-api", engine=container.engine, app=app
    )
    logger.info("api_started", extra={"env": container.settings.app_env})
    try:
        yield
    finally:
        await container.aclose()
        logger.info("api_stopped")
