from typing import Protocol


class EmbeddingProvider(Protocol):
    """Turns text into unit-length vectors of ``EMBEDDING_DIMENSIONS`` values.

    Documents and queries are separate calls because several models expect a
    different instruction prefix for each.
    """

    model: str

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...

    async def aclose(self) -> None: ...
