"""
Offline retrieval benchmark — no LLM calls, deterministic, free to re-run.

Runs the production parser → cleaner → chunker → embedder → Postgres FTS →
RRF → cross-encoder path over a folder of papers and checks whether the passage
that answers each golden question is retrieved.

Needs a THROWAWAY Postgres (its tables are dropped and recreated):

    docker run -d --rm --name verity-eval-pg -e POSTGRES_PASSWORD=eval -p 55432:5432 postgres:16-alpine
    python -m scripts.retrieval_eval --label baseline
"""

import argparse
import asyncio
import glob
import json
import os
import re
import unicodedata
import uuid

import numpy as np
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.ingestion.chunking.factory import get_chunker
from backend.ingestion.cleaning.text_cleaner import clean_page_text, is_clean_chunk
from backend.ingestion.embedding.embedding_service import get_embedding_service
from backend.ingestion.parsers.pdf_parser import PDFParser
from backend.retrieval.dense_retriever import RetrievedChunk
from backend.retrieval.hybrid_retriever import _reciprocal_rank_fusion
from backend.retrieval.reranker import rerank
from backend.retrieval.sparse_retriever import SparseRetriever

DEFAULT_DSN = "postgresql+asyncpg://postgres:eval@localhost:55432/postgres"
TOP_K = 8          # what the chat endpoint asks for
CANDIDATES = 20    # per retriever, as in HybridRetriever

_SCHEMA = [
    "DROP TABLE IF EXISTS chunks, documents",
    "CREATE TABLE documents (id uuid PRIMARY KEY, user_id uuid, domain text)",
    "CREATE TABLE chunks (document_id uuid REFERENCES documents, text text, chunk_index int,"
    " page_number int, search_vector tsvector)",
]


def normalize(value: str) -> str:
    """Make evidence matching independent of PDF layout artefacts."""
    value = unicodedata.normalize("NFKC", value)
    value = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", value)
    return " ".join(value.split())


def build_corpus(corpus_dir: str) -> dict[str, list]:
    """doc_id → chunks, produced exactly as the ingestion pipeline does it."""
    corpus, titles = {}, {}
    for path in sorted(glob.glob(os.path.join(corpus_dir, "*.pdf"))):
        pages = PDFParser(extract_images=False).parse(path)
        for page in pages:
            page.text = clean_page_text(page.text)
        chunks = get_chunker("pdf").chunk([p for p in pages if p.text.strip()])
        doc_id = str(uuid.uuid5(uuid.NAMESPACE_URL, os.path.basename(path)))
        corpus[doc_id] = [c for c in chunks if is_clean_chunk(c.text)]
        titles[doc_id] = os.path.basename(path)[:-4]
    return corpus, titles


async def load_postgres(engine, corpus: dict) -> None:
    async with engine.begin() as conn:
        for statement in _SCHEMA:
            await conn.execute(text(statement))
        for doc_id, chunks in corpus.items():
            await conn.execute(text("INSERT INTO documents (id) VALUES (CAST(:d AS uuid))"), {"d": doc_id})
            await conn.execute(
                text("INSERT INTO chunks VALUES (CAST(:d AS uuid), :t, :i, :p, to_tsvector('english', :t))"),
                [{"d": doc_id, "t": c.text, "i": c.chunk_index, "p": c.page_number} for c in chunks],
            )


def is_hit(chunk: RetrievedChunk, sample: dict, titles: dict) -> bool:
    if sample["paper"] not in titles.get(chunk.document_id, ""):
        return False
    haystack = normalize(chunk.text)
    return any(re.search(pattern, haystack, re.IGNORECASE) for pattern in sample["evidence"])


def score(ranked: list, sample: dict, titles: dict) -> dict:
    rank = next((i for i, c in enumerate(ranked[:TOP_K], 1) if is_hit(c, sample, titles)), None)
    return {
        "hit@1": float(rank == 1),
        "hit@5": float(rank is not None and rank <= 5),
        f"hit@{TOP_K}": float(rank is not None),
        f"mrr@{TOP_K}": 1.0 / rank if rank else 0.0,
    }


async def main(args) -> None:
    with open(args.golden, encoding="utf-8") as f:
        golden = json.load(f)

    corpus, titles = build_corpus(args.corpus)
    flat = [(doc_id, c) for doc_id, chunks in corpus.items() for c in chunks]
    if not flat:
        raise SystemExit(f"No chunks built — are there PDFs in {args.corpus}?")

    embedder = get_embedding_service()
    matrix = np.array(embedder.embed([c.text for _, c in flat]), dtype=np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)

    engine = create_async_engine(args.dsn)
    await load_postgres(engine, corpus)

    def dense(query: str) -> list[RetrievedChunk]:
        vector = np.array(embedder.embed_query(query) if hasattr(embedder, "embed_query") else embedder.embed_one(query), dtype=np.float32)
        sims = matrix @ (vector / np.linalg.norm(vector))
        return [
            RetrievedChunk(flat[i][1].text, flat[i][0], flat[i][1].chunk_index, flat[i][1].page_number, float(sims[i]), None)
            for i in np.argsort(-sims)[:CANDIDATES]
        ]

    totals: dict[str, list] = {}
    sparse_empty, misses = 0, []
    async with AsyncSession(engine) as db:
        for sample in golden:
            dense_hits = dense(sample["q"])
            sparse_hits = await SparseRetriever().retrieve(sample["q"], db=db, top_k=CANDIDATES)
            sparse_empty += not sparse_hits
            # RRF rewrites .score in place, so score the single legs first.
            stages = {"dense": score(dense_hits, sample, titles), "sparse": score(sparse_hits, sample, titles)}
            fused = _reciprocal_rank_fusion([dense_hits, sparse_hits])
            stages["hybrid"] = score(fused, sample, titles)
            final = rerank(sample["q"], fused[:30], TOP_K)
            stages["hybrid+rerank"] = score(final, sample, titles)
            if not stages["hybrid+rerank"][f"hit@{TOP_K}"]:
                misses.append(sample["q"])
            for name, values in stages.items():
                totals.setdefault(name, []).append(values)
    await engine.dispose()

    report = {
        "label": args.label,
        "questions": len(golden),
        "papers": len(corpus),
        "chunks": len(flat),
        "avg_chunk_chars": round(sum(len(c.text) for _, c in flat) / len(flat)),
        "sparse_returned_nothing": sparse_empty,
        "stages": {
            name: {m: round(sum(v[m] for v in rows) / len(rows), 3) for m in rows[0]}
            for name, rows in totals.items()
        },
        "missed": misses,
    }
    print(json.dumps(report, indent=2))
    os.makedirs("reports/retrieval", exist_ok=True)
    with open(f"reports/retrieval/{args.label}.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--label", default="latest", help="name of the report file")
    parser.add_argument("--corpus", default="data/arxiv_papers")
    parser.add_argument("--golden", default="tests/eval/golden_retrieval.json")
    parser.add_argument("--dsn", default=DEFAULT_DSN, help="throwaway Postgres; its tables are dropped")
    asyncio.run(main(parser.parse_args()))
