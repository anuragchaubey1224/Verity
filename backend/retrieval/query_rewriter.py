"""Turn a follow-up question into a standalone search query.

"What are its limitations?" embeds and keyword-matches nothing useful on its
own; the referent lives in the conversation history.
"""

import logging

from backend.core.config import settings
from backend.core.llm import async_llm, provider_kwargs

log = logging.getLogger("verity.retrieval.rewrite")

_TIMEOUT_SECONDS = 6
_MAX_CHARS = 400

_SYSTEM = (
    "Rewrite the user's latest message as a standalone search query. Resolve pronouns and "
    "implicit references using the conversation. If it is already standalone or starts a new "
    "topic, return it unchanged. Do not answer it. Return only the query."
)


async def condense_query(query: str, history: list[dict] | None) -> str:
    """Return a standalone version of `query`; the original on any failure."""
    if not history:
        return query

    conversation = "\n".join(f"{m['role']}: {m['content'][:300]}" for m in history[-4:])
    try:
        resp = await async_llm.with_options(timeout=_TIMEOUT_SECONDS, max_retries=0).chat.completions.create(
            **provider_kwargs(),
            model=settings.fast_llm_model,
            # One user message: some free models (Gemma) reject a system role.
            messages=[{"role": "user", "content": f"{_SYSTEM}\n\nConversation:\n{conversation}\n\nLatest message: {query}"}],
            temperature=0,
            max_tokens=120,
        )
        rewritten = (resp.choices[0].message.content or "").strip().strip('"')
    except Exception as exc:
        log.warning("[rewrite] failed, using original query: %s", exc)
        return query

    if not rewritten or len(rewritten) > _MAX_CHARS or "\n" in rewritten:
        return query
    log.info("[rewrite] %r -> %r", query[:80], rewritten[:80])
    return rewritten
