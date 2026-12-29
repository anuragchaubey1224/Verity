"""Pages → the chunks that get indexed. Shared by ingestion and the benchmark."""

from backend.ingestion.chunking.base import TextChunk
from backend.ingestion.chunking.factory import get_chunker
from backend.ingestion.cleaning.text_cleaner import clean_page_text, is_clean_chunk
from backend.ingestion.parsers.base import ParsedPage


def build_chunks(pages: list[ParsedPage], doc_type: str, title: str) -> list[TextChunk]:
    """Clean, chunk, filter, then head every chunk with the document title.

    A passage from the middle of a paper rarely names it, so on its own it can't
    be matched to a question about that paper, and the LLM can't tell which
    source says what. The quality filter runs first so the title never rescues
    a junk chunk.
    """
    cleaned = [ParsedPage(text=clean_page_text(p.text), page_number=p.page_number) for p in pages]
    chunks = get_chunker(doc_type).chunk([p for p in cleaned if p.text.strip()])
    chunks = [c for c in chunks if is_clean_chunk(c.text)]

    title = title.strip()
    if title:
        for chunk in chunks:
            chunk.text = f"{title}\n{chunk.text}"
            chunk.word_count = len(chunk.text.split())
    return chunks
