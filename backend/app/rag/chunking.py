import re
from collections.abc import Iterator
from dataclasses import dataclass

# The embedding model ignores text beyond 128 tokens, about 400 characters plus the section.
MAX_CHUNK_CHARS = 400

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


@dataclass(frozen=True)
class Chunk:
    source: str
    section: str
    content: str

    @property
    def text_to_embed(self) -> str:
        """The section gives context to chunks that do not name their topic."""
        return f"{self.section}\n{self.content}"


def _markdown_sections(text: str) -> Iterator[tuple[str, str]]:
    """Yield (heading path, body), ignoring '#' lines inside code blocks."""
    path: dict[int, str] = {}
    body: list[str] = []
    in_code = False
    for line in text.splitlines():
        if _FENCE.match(line):
            in_code = not in_code
        heading = None if in_code else _HEADING.match(line)
        if heading is None:
            body.append(line)
            continue
        yield " > ".join(path.values()), "\n".join(body).strip()
        body = []
        level = len(heading[1])
        path = {key: title for key, title in path.items() if key < level}
        path[level] = heading[2]
    yield " > ".join(path.values()), "\n".join(body).strip()


def _split_long(text: str, limit: int) -> Iterator[str]:
    """Cut at the last line break or space that fits, or mid-word if there is none."""
    while len(text) > limit:
        cut = max(text.rfind("\n", 0, limit + 1), text.rfind(" ", 0, limit + 1))
        if cut <= 0:
            cut = limit
        yield text[:cut].rstrip()
        text = text[cut:].lstrip()
    if text:
        yield text


def split_text(text: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    """Group whole paragraphs into pieces of at most `limit` characters."""
    pieces: list[str] = []
    current = ""
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        for part in _split_long(paragraph.strip(), limit):
            if current and len(current) + 2 + len(part) <= limit:
                current = f"{current}\n\n{part}"
            else:
                if current:
                    pieces.append(current)
                current = part
    if current:
        pieces.append(current)
    return pieces


def chunk_markdown(source: str, text: str) -> list[Chunk]:
    return [
        Chunk(source, section, piece)
        for section, body in _markdown_sections(text)
        for piece in split_text(body)
    ]


def chunk_pages(source: str, pages: list[str]) -> list[Chunk]:
    return [
        Chunk(source, f"Página {number}", piece)
        for number, page in enumerate(pages, start=1)
        for piece in split_text(page)
    ]
