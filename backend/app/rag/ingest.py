"""Index the documents (.md, .txt, .pdf): python -m app.rag.ingest"""

import sys
from pathlib import Path

from pypdf import PdfReader

from app.config import get_settings
from app.rag import store
from app.rag.chunking import Chunk, chunk_markdown, chunk_pages, split_text

SUPPORTED_SUFFIXES = {".md", ".txt", ".pdf"}


def load_chunks(docs_dir: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(docs_dir.rglob("*")):
        suffix = path.suffix.lower()
        if not path.is_file() or suffix not in SUPPORTED_SUFFIXES:
            continue
        source = path.relative_to(docs_dir).as_posix()
        if suffix == ".pdf":
            found = chunk_pages(source, [page.extract_text() for page in PdfReader(path).pages])
        elif suffix == ".md":
            found = chunk_markdown(source, path.read_text(encoding="utf-8-sig"))
        else:
            text = path.read_text(encoding="utf-8-sig")
            found = [Chunk(source, "", piece) for piece in split_text(text)]
        if not found:
            print(f"Aviso: {source} no contiene texto (¿PDF escaneado?).", file=sys.stderr)
        chunks.extend(found)
    return chunks


def ingest() -> list[Chunk]:
    """Rebuild the index from the documents folder, dropping deleted documents."""
    docs_dir = get_settings().docs_dir
    if not docs_dir.is_dir():
        raise FileNotFoundError(f"Documents folder not found: {docs_dir}")
    chunks = load_chunks(docs_dir)
    store.replace_all(chunks)
    return chunks


def main() -> None:
    chunks = ingest()
    documents = len({chunk.source for chunk in chunks})
    print(f"Indexados {documents} documentos en {len(chunks)} fragmentos.")


if __name__ == "__main__":
    main()
