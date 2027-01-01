"""Version 1 of the HTTP API."""

from fastapi import APIRouter

from app.api.v1 import (
    alerts,
    auth,
    documents,
    environments,
    incidents,
    logs,
    roles,
    services,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(roles.router)
api_router.include_router(environments.router)
api_router.include_router(services.router)
api_router.include_router(incidents.router)
api_router.include_router(alerts.router)
api_router.include_router(logs.router)
api_router.include_router(documents.router)
