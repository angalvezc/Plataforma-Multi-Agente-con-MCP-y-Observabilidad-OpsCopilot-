from functools import lru_cache
from threading import Lock
from typing import TYPE_CHECKING

from app.config import get_settings

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

# lru_cache alone would let two threads load the model at the same time.
_loading = Lock()


@lru_cache
def _load_model() -> "SentenceTransformer":
    # Imported here because it loads PyTorch, which takes several seconds.
    from sentence_transformers import SentenceTransformer

    name = get_settings().embedding_model
    try:
        # Avoids network requests once the model has been downloaded.
        return SentenceTransformer(name, device="cpu", local_files_only=True)
    except OSError:
        return SentenceTransformer(name, device="cpu")


def embed(texts: list[str]) -> list[list[float]]:
    with _loading:
        model = _load_model()
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return vectors.tolist()
