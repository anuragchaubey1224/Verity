from backend.retrieval.dense_retriever import RetrievedChunk
from backend.retrieval.relevance import is_kb_miss


def _chunk(rerank_score=None):
    return RetrievedChunk("t", "d", 0, None, 0.0, None, rerank_score)


def test_no_chunks_is_a_miss():
    assert is_kb_miss([], 0.9)


def test_reranker_score_decides_over_cosine():
    assert is_kb_miss([_chunk(-10.5)], 0.62)        # off-topic that clears the cosine bar
    assert not is_kb_miss([_chunk(-3.7)], 0.55)     # vague but on-topic question


def test_cosine_is_used_without_reranker():
    assert is_kb_miss([_chunk()], 0.5)
    assert not is_kb_miss([_chunk()], 0.7)
