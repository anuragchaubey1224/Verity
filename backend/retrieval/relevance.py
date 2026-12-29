"""Decide whether the knowledge base actually has something for a query."""

from backend.core.config import settings
from backend.retrieval.dense_retriever import RetrievedChunk


def is_kb_miss(chunks: list[RetrievedChunk], best_dense_score: float) -> bool:
    """True when nothing retrieved is relevant enough to answer from.

    Uses the cross-encoder's score on the best chunk: off-topic questions and
    answerable ones are far apart on it, while their cosine similarities
    overlap. Falls back to cosine when the reranker did not run.
    """
    if not chunks:
        return True
    scores = [c.rerank_score for c in chunks if c.rerank_score is not None]
    if scores:
        return max(scores) < settings.rerank_relevance_threshold
    return best_dense_score < settings.web_fallback_threshold
