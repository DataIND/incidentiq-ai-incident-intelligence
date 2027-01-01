import uuid
from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl

from app.schemas.common import ORMModel

Slug = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", examples=["payment-api"])


class EnvironmentCreate(BaseModel):
    name: str = Slug
    description: str = Field(default="", max_length=1000)
    is_production: bool = False


class EnvironmentRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str
    is_production: bool


class ServiceCreate(BaseModel):
    name: str = Slug
    description: str = Field(default="", max_length=2000)
    tier: int = Field(default=3, ge=1, le=4, description="1 is the most critical")
    owner_team: str | None = Field(default=None, max_length=100)
    repository_url: HttpUrl | None = None


class ServiceUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=2000)
    tier: int | None = Field(default=None, ge=1, le=4)
    owner_team: str | None = Field(default=None, max_length=100)
    repository_url: HttpUrl | None = None
    is_active: bool | None = None


class ServiceRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str
    tier: int
    owner_team: str | None
    repository_url: str | None
    is_active: bool
    created_at: datetime


class DependenciesUpdate(BaseModel):
    depends_on: list[str] = Field(max_length=100, description="Names of services it calls")


class ServiceDetail(ServiceRead):
    depends_on: list[str]
    used_by: list[str]
