import re
import zlib

import pytest
from mcp import Client
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.config import get_settings
from app.mcp_server.server import mcp
from app.rag import embeddings, store
from app.rag.chunking import chunk_markdown, split_text
from app.rag.ingest import ingest


def fake_embed(texts: list[str]) -> list[list[float]]:
    """Bag of words: texts that share words are similar. Needs no model."""
    vectors = []
    for text in texts:
        vector = [0.01] * 256
        for word in re.findall(r"\w+", text.lower()):
            vector[zlib.crc32(word.encode()) % 256] += 1.0
        vectors.append(vector)
    return vectors


@pytest.fixture
def docs_dir(tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    docs.mkdir()
    monkeypatch.setenv("DOCS_DIR", str(docs))
    monkeypatch.setenv("CHROMA_DIR", str(tmp_path / "chroma"))
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    get_settings.cache_clear()
    store.get_client.cache_clear()
    yield docs
    store.get_client.cache_clear()
    get_settings.cache_clear()


async def search_docs(**arguments):
    async with Client(mcp) as client:
        return (await client.call_tool("search_docs", arguments)).structured_content


def test_markdown_keeps_heading_path_and_ignores_comments_in_code():
    text = "# Guía\nIntro\n## Pasos\n```bash\n# no es un título\nls\n```\n## Fin\nListo"
    chunks = chunk_markdown("a.md", text)
    assert [chunk.section for chunk in chunks] == ["Guía", "Guía > Pasos", "Guía > Fin"]
    assert "# no es un título" in chunks[1].content


@pytest.mark.parametrize("text", ["palabra " * 500, "x" * 2000, "uno\n\n" * 400])
def test_split_text_respects_limit_without_losing_text(text):
    pieces = split_text(text, limit=100)
    assert all(0 < len(piece) <= 100 for piece in pieces)
    assert "".join("".join(pieces).split()) == "".join(text.split())


def test_ingest_replaces_changed_and_deleted_documents(docs_dir):
    (docs_dir / "a.md").write_text("# A\nserpiente\n## B\notra", encoding="utf-8")
    (docs_dir / "b.txt").write_text("elefante", encoding="utf-8")
    assert len(ingest()) == 3
    (docs_dir / "b.txt").unlink()
    (docs_dir / "a.md").write_text("# A\ntortuga", encoding="utf-8")
    ingest()
    assert [match.content for match in store.search("serpiente elefante", top_k=10)] == ["tortuga"]


async def test_search_docs_says_when_nothing_is_indexed(docs_dir):
    result = await search_docs(query="504")
    assert result["available"] is False
    assert result["matches"] == []


async def test_search_docs_returns_best_match_first(docs_dir):
    (docs_dir / "red.md").write_text("# Red\nreiniciar el router", encoding="utf-8")
    (docs_dir / "disco.md").write_text("# Disco\nliberar espacio en disco", encoding="utf-8")
    ingest()
    result = await search_docs(query="espacio en disco", top_k=2)
    assert result["available"] is True
    assert [match["source"] for match in result["matches"]] == ["disco.md", "red.md"]
    assert result["matches"][0]["score"] > result["matches"][1]["score"]


def write_pdf(path, pages: list[str]) -> None:
    """Minimal PDF with one line of text per page."""
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=300, height=300)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 20 200 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)


def test_ingest_reads_pdf_pages(docs_dir):
    write_pdf(docs_dir / "manual.pdf", ["primera", "segunda"])
    chunks = ingest()
    assert [(chunk.section, chunk.content) for chunk in chunks] == [
        ("Página 1", "primera"),
        ("Página 2", "segunda"),
    ]
