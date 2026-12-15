from __future__ import annotations

import os

import pytest
from langchain_core.messages import HumanMessage

pytestmark = pytest.mark.live


@pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="GEMINI_API_KEY is not set")
async def test_live_gemini_chat_and_embeddings():
    from src.app.config import settings
    from src.app.providers import get_embeddings, get_llm

    settings.llm_provider = "gemini"
    get_embeddings.cache_clear()

    vector = await get_embeddings().aembed_query("teste de integração")
    assert len(vector) == settings.embedding_dim

    response = await get_llm(temperature=0).ainvoke(
        [HumanMessage(content="Responda somente: ok")]
    )
    content = response.content if isinstance(response.content, str) else str(response.content)
    assert content.strip()
