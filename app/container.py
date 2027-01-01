"""Process-wide dependencies, shared by the API and the workers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import cached_property
from typing import TYPE_CHECKING

from celery import Celery
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings
from app.infrastructure.database import SessionFactory, create_engine, create_session_factory
from app.infrastructure.rabbitmq import CeleryTaskPublisher, TaskPublisher, create_celery
from app.infrastructure.rate_limiter import RateLimiter
from app.infrastructure.redis import create_redis
from app.infrastructure.unit_of_work import UnitOfWork

if TYPE_CHECKING:
    from app.integrations.storage.base import ObjectStorage
    from app.llm.router import LLMRouter
    from app.rag.embeddings.base import EmbeddingProvider
    from app.rag.rag_service import RAGService


class Container:
    """Builds each dependency on first use, so a process only pays for what it needs."""

    def __init__(
        self,
        settings: Settings,
        *,
        pooled: bool = True,
        publisher: TaskPublisher | None = None,
    ) -> None:
        self.settings = settings
        self._pooled = pooled
        self._publisher = publisher

    @cached_property
    def engine(self) -> AsyncEngine:
        return create_engine(self.settings, pooled=self._pooled)

    @cached_property
    def sessions(self) -> SessionFactory:
        return create_session_factory(self.engine)

    @cached_property
    def redis(self) -> Redis:
        return create_redis(self.settings)

    @cached_property
    def celery(self) -> Celery:
        return create_celery(self.settings)

    @cached_property
    def publisher(self) -> TaskPublisher:
        return self._publisher or CeleryTaskPublisher(self.celery)

    @cached_property
    def rate_limiter(self) -> RateLimiter:
        return RateLimiter(self.redis, enabled=self.settings.rate_limit_enabled)

    @cached_property
    def storage(self) -> "ObjectStorage":
        from app.integrations.storage import create_storage

        return create_storage(self.settings)

    @cached_property
    def llm(self) -> "LLMRouter":
        from app.llm.factory import create_llm_router

        return create_llm_router(self.settings, self.sessions)

    @cached_property
    def embeddings(self) -> "EmbeddingProvider":
        from app.rag.embeddings.provider import create_embedding_provider

        return create_embedding_provider(self.settings, self.redis)

    @cached_property
    def rag(self) -> "RAGService":
        from app.rag.rag_service import RAGService
        from app.rag.retrieval.hybrid_search import HybridSearch

        search = HybridSearch(self.sessions, self.embeddings, self.settings)
        return RAGService(search=search, llm=self.llm, settings=self.settings)

    @asynccontextmanager
    async def unit_of_work(self) -> AsyncIterator[UnitOfWork]:
        async with UnitOfWork(self.sessions, self.publisher) as uow:
            yield uow

    async def aclose(self) -> None:
        for name in ("llm", "embeddings", "redis"):
            if name in self.__dict__:
                await getattr(self, name).aclose()
        if "engine" in self.__dict__:
            await self.engine.dispose()
