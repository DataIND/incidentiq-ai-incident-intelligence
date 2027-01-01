import uuid
from datetime import datetime

from sqlalchemy import func, select, update

from app.core.permissions import ADMIN_ROLE
from app.models.role import Role
from app.models.user import RefreshToken, User
from app.repositories.base import Repository


class UserRepository(Repository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        return await self.session.scalar(select(User).where(User.email == email.lower()))

    async def lock_active_admins(self) -> int:
        """Count active admins under a lock, so two demotions cannot both succeed."""
        ids = await self.session.scalars(
            select(User.id)
            .join(Role)
            .where(Role.name == ADMIN_ROLE, User.is_active)
            .order_by(User.id)
            .with_for_update(of=User)
        )
        return len(ids.all())

    async def revoke_tokens(
        self, *, now: datetime, user_id: uuid.UUID | None = None, family_id: uuid.UUID | None = None
    ) -> None:
        query = update(RefreshToken).where(RefreshToken.revoked_at.is_(None))
        if user_id:
            query = query.where(RefreshToken.user_id == user_id)
        if family_id:
            query = query.where(RefreshToken.family_id == family_id)
        await self.session.execute(query.values(revoked_at=now))


class RoleRepository(Repository[Role]):
    model = Role

    async def get_by_name(self, name: str) -> Role | None:
        return await self.session.scalar(select(Role).where(Role.name == name))

    async def user_count(self, role_id: uuid.UUID) -> int:
        query = select(func.count()).select_from(User).where(User.role_id == role_id)
        return await self.session.scalar(query) or 0
