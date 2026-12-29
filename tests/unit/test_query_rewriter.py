from types import SimpleNamespace

import pytest

from backend.retrieval import query_rewriter

HISTORY = [{"role": "user", "content": "What is HyDE?"}, {"role": "assistant", "content": "A retrieval method."}]


def _fake_llm(reply=None, error=None):
    async def create(**kwargs):
        if error:
            raise error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    client.with_options = lambda **kwargs: client
    return client


@pytest.mark.asyncio
async def test_first_turn_is_not_rewritten(monkeypatch):
    monkeypatch.setattr(query_rewriter, "async_llm", _fake_llm(error=AssertionError("must not call")))
    assert await query_rewriter.condense_query("What is HyDE?", []) == "What is HyDE?"


@pytest.mark.asyncio
async def test_follow_up_is_rewritten(monkeypatch):
    monkeypatch.setattr(query_rewriter, "async_llm", _fake_llm('"What are the limitations of HyDE?"'))
    result = await query_rewriter.condense_query("what are its limitations?", HISTORY)
    assert result == "What are the limitations of HyDE?"


@pytest.mark.asyncio
@pytest.mark.parametrize("llm", [
    _fake_llm(error=TimeoutError()),
    _fake_llm(""),
    _fake_llm("Sure! Here is the answer:\nHyDE ..."),
])
async def test_bad_rewrite_falls_back_to_original(monkeypatch, llm):
    monkeypatch.setattr(query_rewriter, "async_llm", llm)
    assert await query_rewriter.condense_query("its limits?", HISTORY) == "its limits?"
