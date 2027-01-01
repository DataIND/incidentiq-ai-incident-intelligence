"""Selects the embedding client and caches query embeddings."""

import hashlib
import json
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import Settings
from app.core.exceptions import ValidationFailedError
from app.llm.embeddings import GeminiEmbeddings, HashEmbeddings, OllamaEmbeddings, OpenAIEmbeddings
from app.rag.embeddings.base import EmbeddingProvider

logger = logging.getLogger(__name__)
_CACHE_SECONDS = 24 * 3600


class CachedEmbeddings:
    """Caches queries only: documents are embedded once and stored in PostgreSQL."""

    def __init__(self, inner: EmbeddingProvider, redis: Redis) -> None:
        self._inner = inner
        self._redis = redis
        self.model = inner.model

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return await self._inner.embed_documents(texts)

    async def embed_query(self, text: str) -> list[float]:
        key = f"embedding:{self.model}:{hashlib.sha256(text.encode()).hexdigest()}"
        try:
            if cached := await self._redis.get(key):
                return json.loads(cached)
        except (RedisError, OSError):
            logger.warning("embedding_cache_unavailable")
        vector = await self._inner.embed_query(text)
        try:
            await self._redis.set(key, json.dumps(vector), ex=_CACHE_SECONDS)
        except (RedisError, OSError):
            logger.warning("embedding_cache_unavailable")
        return vector

    async def aclose(self) -> None:
        await self._inner.aclose()


def create_embedding_provider(settings: Settings, redis: Redis) -> EmbeddingProvider:
    timeout = settings.llm_timeout_seconds
    model = settings.embedding_model
    match settings.embedding_provider:
        case "hash":
            return HashEmbeddings()
        case "ollama":
            inner: EmbeddingProvider = OllamaEmbeddings(
                base_url=settings.ollama_base_url, model=model, timeout=timeout
            )
        case "openai":
            inner = OpenAIEmbeddings(
                api_key=settings.openai_api_key.get_secret_value(),
                base_url=settings.openai_base_url,
                model=model,
                timeout=timeout,
            )
        case "gemini":
            inner = GeminiEmbeddings(
                api_key=settings.gemini_api_key.get_secret_value(), model=model, timeout=timeout
            )
        case other:
            raise ValidationFailedError(f"Unknown embedding provider '{other}'")
    return CachedEmbeddings(inner, redis)
