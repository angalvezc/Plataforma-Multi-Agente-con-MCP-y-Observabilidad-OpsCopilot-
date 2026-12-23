import re
from dataclasses import dataclass
from functools import lru_cache

import chromadb
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection

from app.config import get_settings
from app.rag import embeddings
from app.rag.chunking import Chunk


@dataclass(frozen=True)
class SearchMatch:
    source: str
    section: str
    content: str
    score: float


@lru_cache
def get_client() -> ClientAPI:
    path = get_settings().chroma_dir
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=str(path), settings=chromadb.Settings(anonymized_telemetry=False)
    )


def get_collection() -> Collection:
    # One collection per model: vectors from different models cannot be compared.
    model = re.sub(r"[^a-zA-Z0-9]+", "-", get_settings().embedding_model).strip("-")
    return get_client().get_or_create_collection(
        f"docs-{model}",
        embedding_function=None,
        configuration={"hnsw": {"space": "cosine"}},
    )


def replace_all(chunks: list[Chunk]) -> None:
    """Make the index contain exactly these chunks."""
    collection = get_collection()
    ids = [f"{index:06d}" for index in range(len(chunks))]
    if chunks:
        # Embedding first: if it fails, the previous index is still intact.
        vectors = embeddings.embed([chunk.text_to_embed for chunk in chunks])
        batch = get_client().get_max_batch_size()
        for start in range(0, len(chunks), batch):
            part = slice(start, start + batch)
            collection.upsert(
                ids=ids[part],
                embeddings=vectors[part],
                documents=[chunk.content for chunk in chunks[part]],
                metadatas=[
                    {"source": chunk.source, "section": chunk.section} for chunk in chunks[part]
                ],
            )
    stale = sorted(set(collection.get(include=[])["ids"]) - set(ids))
    if stale:
        collection.delete(ids=stale)


def is_empty() -> bool:
    return get_collection().count() == 0


def search(query: str, top_k: int) -> list[SearchMatch]:
    """Most similar chunks, best first. The score is the cosine similarity (1 = identical)."""
    result = get_collection().query(
        query_embeddings=embeddings.embed([query]),
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )
    return [
        SearchMatch(metadata["source"], metadata["section"], document, round(1 - distance, 3))
        for document, metadata, distance in zip(
            result["documents"][0], result["metadatas"][0], result["distances"][0], strict=True
        )
    ]
