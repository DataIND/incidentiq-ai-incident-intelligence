import uuid
from datetime import UTC, datetime

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, ValidationFailedError
from app.core.security import (
    constant_time_equals,
    create_token,
    decode_token,
    hash_password,
    hash_token,
    needs_rehash,
    verify_password,
)
from app.infrastructure.unit_of_work import UnitOfWork
from app.models.user import RefreshToken, User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import TokenPair


class AuthService:
    def __init__(self, uow: UnitOfWork, settings: Settings) -> None:
        self.uow = uow
        self.settings = settings
        self.users = UserRepository(uow.session)

    async def login(self, email: str, password: str) -> TokenPair:
        user = await self.users.get_by_email(email)
        valid = verify_password(password, user.hashed_password if user else None)
        if user is None or not valid or not user.is_active:
            self.uow.audit("auth.login_failed", "user", user.id if user else None)
            await self.uow.commit()
            raise AuthenticationError("Incorrect email or password")
        if needs_rehash(user.hashed_password):
            user.hashed_password = hash_password(password)
        user.last_login_at = datetime.now(UTC)
        tokens = self._issue(user, family_id=uuid.uuid4())
        self.uow.audit("auth.login", "user", user.id, actor_id=user.id)
        await self.uow.commit()
        return tokens

    async def refresh(self, token: str) -> TokenPair:
        """Exchange a refresh token for a new pair; each one works once.

        Presenting a used token means it was stolen or replayed, so the whole
        login session is revoked.
        """
        claims = decode_token(self.settings, token, kind="refresh")
        stored = await self.uow.session.get(RefreshToken, claims.token_id, with_for_update=True)
        if stored is None or not constant_time_equals(stored.token_hash, hash_token(token)):
            raise AuthenticationError()
        now = datetime.now(UTC)
        if stored.revoked_at is not None:
            await self.users.revoke_tokens(now=now, family_id=stored.family_id)
            self.uow.audit("auth.refresh_reuse", "user", stored.user_id, actor_id=stored.user_id)
            await self.uow.commit()
            raise AuthenticationError()
        user = await self.users.get(stored.user_id)
        if user is None or not user.is_active or user.token_version != claims.token_version:
            raise AuthenticationError()
        stored.revoked_at = now
        tokens = self._issue(user, family_id=stored.family_id)
        await self.uow.commit()
        return tokens

    async def logout(self, token: str) -> None:
        claims = decode_token(self.settings, token, kind="refresh")
        stored = await self.uow.session.get(RefreshToken, claims.token_id)
        if stored is not None:
            await self.users.revoke_tokens(now=datetime.now(UTC), family_id=stored.family_id)
            self.uow.audit("auth.logout", "user", stored.user_id, actor_id=stored.user_id)
            await self.uow.commit()

    async def change_password(self, user: User, current: str, new: str) -> None:
        if not verify_password(current, user.hashed_password):
            raise ValidationFailedError("The current password is incorrect")
        user.hashed_password = hash_password(new)
        user.token_version += 1
        await self.users.revoke_tokens(now=datetime.now(UTC), user_id=user.id)
        self.uow.audit("auth.password_changed", "user", user.id, actor_id=user.id)
        await self.uow.commit()

    def _issue(self, user: User, *, family_id: uuid.UUID) -> TokenPair:
        access, _ = create_token(
            self.settings, user_id=user.id, token_version=user.token_version, kind="access"
        )
        refresh, claims = create_token(
            self.settings, user_id=user.id, token_version=user.token_version, kind="refresh"
        )
        self.uow.session.add(
            RefreshToken(
                id=claims.token_id,
                user_id=user.id,
                family_id=family_id,
                token_hash=hash_token(refresh),
                expires_at=claims.expires_at,
            )
        )
        return TokenPair(
            access_token=access,
            refresh_token=refresh,
            expires_in=self.settings.access_token_minutes * 60,
        )
