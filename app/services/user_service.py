import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.exceptions import ConflictError, NotFoundError, ValidationFailedError
from app.core.permissions import ADMIN_ROLE, DEFAULT_ROLES
from app.core.security import hash_password
from app.infrastructure.unit_of_work import UnitOfWork
from app.models.role import Role
from app.models.user import User
from app.repositories.user_repository import RoleRepository, UserRepository
from app.schemas.user import RoleCreate, RoleUpdate, UserCreate, UserUpdate


class UserService:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow
        self.users = UserRepository(uow.session)
        self.roles = RoleRepository(uow.session)

    async def ensure_default_roles(self) -> None:
        """Create the built-in roles, and bring their permissions up to date."""
        for name, (description, permissions) in DEFAULT_ROLES.items():
            role = await self.roles.get_by_name(name)
            if role is None:
                role = self.roles.add(Role(name=name, is_system=True))
            role.description = description
            role.permissions = [p.value for p in permissions]
        await self.uow.session.flush()

    async def create(self, data: UserCreate, *, actor_id: uuid.UUID | None) -> User:
        email = data.email.lower()
        if await self.users.get_by_email(email):
            raise ConflictError("A user with this email already exists")
        role = await self._role(data.role)
        user = self.users.add(
            User(
                email=email,
                full_name=data.full_name,
                hashed_password=hash_password(data.password.get_secret_value()),
                role=role,
            )
        )
        await self.uow.session.flush()
        self.uow.audit("user.created", "user", user.id, actor_id=actor_id, role=role.name)
        await self.uow.commit()
        return user

    async def get(self, user_id: uuid.UUID) -> User:
        user = await self.users.get(user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user

    async def list(self, *, limit: int, offset: int) -> tuple[Sequence[User], int]:
        query = select(User).order_by(User.email)
        return await self.users.paginate(query, limit=limit, offset=offset)

    async def update(self, user_id: uuid.UUID, data: UserUpdate, *, actor_id: uuid.UUID) -> User:
        admins = await self.users.lock_active_admins()
        user = await self.get(user_id)
        role = await self._role(data.role) if data.role else user.role
        is_active = user.is_active if data.is_active is None else data.is_active
        loses_admin = (
            user.is_active
            and user.role.name == ADMIN_ROLE
            and (not is_active or role.name != ADMIN_ROLE)
        )
        if loses_admin and admins <= 1:
            raise ConflictError("The last active administrator cannot be removed")
        if data.full_name:
            user.full_name = data.full_name
        if user.is_active and not is_active:
            user.token_version += 1
            await self.users.revoke_tokens(now=datetime.now(UTC), user_id=user.id)
        user.role = role
        user.is_active = is_active
        changes = data.model_dump(exclude_unset=True)
        self.uow.audit("user.updated", "user", user.id, actor_id=actor_id, **changes)
        await self.uow.commit()
        return user

    async def list_roles(self) -> Sequence[Role]:
        return (await self.uow.session.scalars(select(Role).order_by(Role.name))).all()

    async def create_role(self, data: RoleCreate, *, actor_id: uuid.UUID) -> Role:
        if await self.roles.get_by_name(data.name):
            raise ConflictError("A role with this name already exists")
        role = self.roles.add(
            Role(
                name=data.name,
                description=data.description,
                permissions=sorted({p.value for p in data.permissions}),
            )
        )
        await self.uow.session.flush()
        self.uow.audit(
            "role.created", "role", role.id, actor_id=actor_id, permissions=role.permissions
        )
        await self.uow.commit()
        return role

    async def update_role(
        self, role_id: uuid.UUID, data: RoleUpdate, *, actor_id: uuid.UUID
    ) -> Role:
        role = await self._custom_role(role_id)
        if data.description is not None:
            role.description = data.description
        if data.permissions is not None:
            role.permissions = sorted({p.value for p in data.permissions})
        self.uow.audit(
            "role.updated", "role", role.id, actor_id=actor_id, permissions=role.permissions
        )
        await self.uow.commit()
        return role

    async def delete_role(self, role_id: uuid.UUID, *, actor_id: uuid.UUID) -> None:
        role = await self._custom_role(role_id)
        if await self.roles.user_count(role.id):
            raise ConflictError("The role is still assigned to users")
        await self.uow.session.delete(role)
        self.uow.audit("role.deleted", "role", role.id, actor_id=actor_id, name=role.name)
        await self.uow.commit()

    async def _custom_role(self, role_id: uuid.UUID) -> Role:
        role = await self.roles.get(role_id)
        if role is None:
            raise NotFoundError("Role not found")
        if role.is_system:
            raise ConflictError("Built-in roles cannot be changed")
        return role

    async def _role(self, name: str) -> Role:
        role = await self.roles.get_by_name(name)
        if role is None:
            raise ValidationFailedError(f"Unknown role '{name}'")
        return role
