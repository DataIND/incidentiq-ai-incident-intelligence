"""Embedding clients for each vendor."""

import hashlib
import math
import re

import httpx

from app.core.constants import EMBEDDING_DIMENSIONS
from app.llm.base import LLMPermanentError, LLMTransientError, error_for_status


def _checked(vectors: list[list[float]], expected: int, model: str) -> list[list[float]]:
    if len(vectors) != expected:
        raise LLMTransientError(f"{model} returned {len(vectors)} vectors for {expected} texts")
    for vector in vectors:
        if len(vector) != EMBEDDING_DIMENSIONS:
            raise LLMPermanentError(
                f"{model} returns {len(vector)} dimensions; the database stores "
                f"{EMBEDDING_DIMENSIONS}. Choose another model or migrate the column."
            )
    return [_normalise(vector) for vector in vectors]


def _normalise(vector: list[float]) -> list[float]:
    length = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / length for v in vector]


class OllamaEmbeddings:
    def __init__(self, *, base_url: str, model: str, timeout: float) -> None:
        self.model = model
        self._client = httpx.AsyncClient(base_url=base_url, timeout=timeout)
        # nomic-embed-text is trained with these task prefixes.
        nomic = model.startswith("nomic-embed")
        self._document_prefix = "search_document: " if nomic else ""
        self._query_prefix = "search_query: " if nomic else ""

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return await self._embed([self._document_prefix + text for text in texts])

    async def embed_query(self, text: str) -> list[float]:
        return (await self._embed([self._query_prefix + text]))[0]

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        body = {"model": self.model, "input": texts, "truncate": True}
        try:
            response = await self._client.post("/api/embed", json=body)
        except httpx.HTTPError as exc:
            raise LLMTransientError(f"Ollama is unreachable: {exc!r}") from exc
        if response.is_error:
            raise error_for_status(response.status_code, f"Ollama: {response.text[:300]}")
        return _checked(response.json()["embeddings"], len(texts), self.model)

    async def aclose(self) -> None:
        await self._client.aclose()


class OpenAIEmbeddings:
    def __init__(self, *, api_key: str, base_url: str | None, model: str, timeout: float) -> None:
        from openai import AsyncOpenAI

        self.model = model
        self._client = AsyncOpenAI(api_key=api_key or "unused", base_url=base_url, timeout=timeout)

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        import openai

        try:
            result = await self._client.embeddings.create(
                model=self.model, input=texts, dimensions=EMBEDDING_DIMENSIONS
            )
        except openai.APIStatusError as exc:
            raise error_for_status(exc.status_code, f"OpenAI: {exc.message}") from exc
        except openai.APIConnectionError as exc:
            raise LLMTransientError(f"OpenAI is unreachable: {exc}") from exc
        return _checked([item.embedding for item in result.data], len(texts), self.model)

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed_documents([text]))[0]

    async def aclose(self) -> None:
        await self._client.close()


class GeminiEmbeddings:
    def __init__(self, *, api_key: str, model: str, timeout: float) -> None:
        from google import genai
        from google.genai import types

        self.model = model
        options = types.HttpOptions(timeout=int(timeout * 1000))
        self._client = genai.Client(api_key=api_key, http_options=options)

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return await self._embed(texts, "RETRIEVAL_DOCUMENT")

    async def embed_query(self, text: str) -> list[float]:
        return (await self._embed([text], "RETRIEVAL_QUERY"))[0]

    async def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        from google.genai import errors, types

        config = types.EmbedContentConfig(
            task_type=task_type, output_dimensionality=EMBEDDING_DIMENSIONS
        )
        try:
            result = await self._client.aio.models.embed_content(
                model=self.model, contents=list(texts), config=config
            )
        except errors.APIError as exc:
            raise error_for_status(exc.code, f"Gemini: {exc.message}") from exc
        except Exception as exc:
            raise LLMTransientError(f"Gemini is unreachable: {exc!r}") from exc
        vectors = [list(item.values or []) for item in result.embeddings or []]
        return _checked(vectors, len(texts), self.model)

    async def aclose(self) -> None:
        await self._client.aio.aclose()


class HashEmbeddings:
    """Hashed bag of words. Needs no model, so tests are fast and repeatable."""

    model = "hash"

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    @staticmethod
    def _embed(text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        for word in re.findall(r"[a-z0-9]{3,}", text.lower()):
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4], "big") % EMBEDDING_DIMENSIONS] += 1.0
        return _normalise(vector)

    async def aclose(self) -> None:
        return None
