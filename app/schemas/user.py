import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, SecretStr

from app.core.permissions import Permission
from app.schemas.common import ORMModel


class RoleCreate(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,62}$")
    description: str = Field(default="", max_length=500)
    permissions: list[Permission]


class RoleUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=500)
    permissions: list[Permission] | None = None


class RoleRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str
    permissions: list[str]
    is_system: bool


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    password: SecretStr = Field(min_length=12, max_length=256)
    role: str


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    role: str | None = None
    is_active: bool | None = None


class UserRead(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    role: RoleRead
    last_login_at: datetime | None
    created_at: datetime
