"""One database transaction, plus the tasks to publish once it has committed."""

import uuid
from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.core.exceptions import ConflictError
from app.core.logging import request_id_var
from app.core.redaction import redact_value
from app.infrastructure.database import SessionFactory
from app.infrastructure.rabbitmq import TaskPublisher
from app.models.audit import AuditLog


class UnitOfWork:
    """Services change state through ``session`` and finish with ``commit``.

    Leaving the context without committing rolls everything back. Tasks added with
    ``enqueue`` are published only after the commit, so a worker never receives an
    id that it cannot see yet.
    """

    session: AsyncSession

    def __init__(self, sessions: SessionFactory, publisher: TaskPublisher) -> None:
        self._sessions = sessions
        self._publisher = publisher
        self._tasks: list[tuple[str, tuple[str, ...]]] = []

    async def __aenter__(self) -> Self:
        self.session = self._sessions()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.session.close()

    def enqueue(self, task: str, *args: str) -> None:
        self._tasks.append((task, args))

    def audit(
        self,
        action: str,
        resource_type: str,
        resource_id: object = None,
        *,
        actor_id: uuid.UUID | None = None,
        **details: object,
    ) -> None:
        """Record an audit entry in the same transaction as the change it describes."""
        self.session.add(
            AuditLog(
                actor_id=actor_id,
                action=action,
                resource_type=resource_type,
                resource_id=None if resource_id is None else str(resource_id),
                request_id=request_id_var.get(),
                details=redact_value(details),
            )
        )

    async def commit(self) -> None:
        try:
            await self.session.commit()
        except StaleDataError as exc:
            await self.session.rollback()
            raise ConflictError("The record was changed by someone else; reload it") from exc
        tasks, self._tasks = self._tasks, []
        for name, args in tasks:
            await self._publisher.publish(name, *args)
