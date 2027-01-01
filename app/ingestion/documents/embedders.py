"""Embeds chunks in batches."""

from app.ingestion.documents.chunker import Chunk
from app.rag.embeddings.base import EmbeddingProvider


async def embed_chunks(
    provider: EmbeddingProvider, chunks: list[Chunk], *, batch_size: int
) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        vectors += await provider.embed_documents([chunk.embedding_text for chunk in batch])
    return vectors
