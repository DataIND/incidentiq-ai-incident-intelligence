import uuid
from datetime import datetime

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin, fk
from app.models.role import Role


class User(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    role_id: Mapped[uuid.UUID] = fk("roles.id", ondelete="RESTRICT")
    # Raised on password change or deactivation to invalidate every issued token.
    token_version: Mapped[int] = mapped_column(default=0)
    last_login_at: Mapped[datetime | None]

    role: Mapped[Role] = relationship(lazy="joined")


class RefreshToken(Base):
    """One row per refresh token. Tokens rotate; reusing one revokes its whole family."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id", ondelete="CASCADE")
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(index=True)
    revoked_at: Mapped[datetime | None]
