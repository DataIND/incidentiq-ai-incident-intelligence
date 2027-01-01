"""Shared repository behaviour."""

import uuid
from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class Repository(Generic[ModelT]):
    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, id_: uuid.UUID | int, *, for_update: bool = False) -> ModelT | None:
        return await self.session.get(
            self.model, id_, with_for_update=for_update or None, populate_existing=for_update
        )

    def add(self, instance: ModelT) -> ModelT:
        self.session.add(instance)
        return instance

    async def paginate(
        self, query: Select[Any], *, limit: int, offset: int
    ) -> tuple[Sequence[ModelT], int]:
        total = await self.session.scalar(
            select(func.count()).select_from(query.order_by(None).subquery())
        )
        rows = await self.session.scalars(query.limit(limit).offset(offset))
        return rows.unique().all(), total or 0
