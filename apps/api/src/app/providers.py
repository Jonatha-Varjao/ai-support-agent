from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import unicodedata
import uuid
from functools import lru_cache

import mlflow
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

from .config import settings

logger = logging.getLogger(__name__)
NO_INFO_SENTINEL = "[[NO_INFO]]"

_WORD_RE = re.compile(r"\w+", re.UNICODE)
_URL_RE = re.compile(r"https?://[^\s]+")
_STOPWORDS = frozenset(
    "a ao aos aquela aquele as ate com como da das de dela delas dele deles depois do dos e ela "
    "elas ele eles em entre era essa esse esta estes eu foi ha isso ja mais mas me mesmo meu minha "
    "minhas muito na nao nas nem no nos num numa o os ou para pela pelo pelos por qual quando que "
    "quem se sem ser seu seus so sua suas tambem te tem ter tu um uma voce".split()
)


def _tokens(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", text.lower())
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    return [token for token in _WORD_RE.findall(normalized) if token not in _STOPWORDS]


def deterministic_embedding(text: str, dim: int) -> list[float]:
    vector = [0.0] * dim
    for token in _tokens(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        vector[int.from_bytes(digest[:4], "big") % dim] += 1.0 if digest[4] & 1 else -1.0
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


class DeterministicEmbeddings(Embeddings):
    """Deterministic hash embeddings for local development and tests."""

    def __init__(self, dim: int):
        self.dim = dim

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [deterministic_embedding(text, self.dim) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return deterministic_embedding(text, self.dim)

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.embed_documents(texts)

    async def aembed_query(self, text: str) -> list[float]:
        return self.embed_query(text)


def _content_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block["text"] if isinstance(block, dict) and isinstance(block.get("text"), str)
            else block if isinstance(block, str) else ""
            for block in content
        )
    return ""


class DeterministicChatModel(BaseChatModel):
    """Scripted model for local development and tests.

    It answers from the last message and emits a `web_fetch` tool call when a
    URL is present in the user message, so the real MCP/tool pipeline executes.
    """

    @property
    def _llm_type(self) -> str:
        return "deterministic"

    def bind_tools(self, tools, *, tool_choice: str | None = None, **kwargs):
        return self

    def _response_for(self, messages: list[BaseMessage]) -> AIMessage:
        last = messages[-1] if messages else None
        if isinstance(last, ToolMessage):
            return AIMessage(content=f"Resultado da ferramenta: {_content_text(last.content)[:1000]}")
        text = _content_text(last.content) if isinstance(last, HumanMessage) else ""
        if "__no_info__" in text.lower():
            return AIMessage(content=f"{NO_INFO_SENTINEL} Não encontrei essa informação.")
        match = _URL_RE.search(text)
        if match:
            return AIMessage(
                content="",
                tool_calls=[{
                    "name": "web_fetch",
                    "args": {"url": match.group(0).rstrip(".,)!?")},
                    "id": f"call_{uuid.uuid4().hex[:8]}",
                    "type": "tool_call",
                }],
            )
        return AIMessage(content=f"Resposta determinística para: {text}" if text else "Resposta determinística.")

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._response_for(messages))])

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return self._generate(messages, stop, run_manager, **kwargs)

    async def _astream(self, messages, stop=None, run_manager=None, **kwargs):
        message = self._response_for(messages)
        if message.tool_calls:
            chunks = [
                {
                    "name": tc["name"],
                    "args": json.dumps(tc["args"]),
                    "id": tc["id"],
                    "index": index,
                }
                for index, tc in enumerate(message.tool_calls)
            ]
            chunk = AIMessageChunk(content=message.content, tool_call_chunks=chunks)
        else:
            chunk = AIMessageChunk(content=message.content)
        yield ChatGenerationChunk(message=chunk)


def _provider() -> str:
    configured = settings.llm_provider.strip().lower()
    return ("gemini" if settings.gemini_api_key else "deterministic") if configured == "auto" else configured


def get_llm(temperature: float = 0.7) -> BaseChatModel:
    if _provider() == "gemini" and settings.gemini_api_key:
        return ChatGoogleGenerativeAI(
            model="gemini-3.1-flash-lite",
            google_api_key=settings.gemini_api_key,
            temperature=temperature,
            convert_system_message_to_human=True,
        )
    if _provider() != "deterministic":
        logger.warning("AI provider %r is unavailable; using deterministic provider.", _provider())
    return DeterministicChatModel()


@lru_cache(maxsize=1)
def get_embeddings() -> Embeddings:
    if _provider() == "gemini" and settings.gemini_api_key:
        return GoogleGenerativeAIEmbeddings(
            model="models/gemini-embedding-001",
            google_api_key=settings.gemini_api_key,
            output_dimensionality=settings.embedding_dim,
        )
    if _provider() != "deterministic":
        logger.warning("GEMINI_API_KEY not set. Using deterministic embeddings.")
    return DeterministicEmbeddings(dim=settings.embedding_dim)


@mlflow.trace(span_type="EMBEDDING")
async def warmup_embeddings() -> None:
    """Validate the Gemini API key by running one embedding."""
    embeddings = get_embeddings()
    if isinstance(embeddings, DeterministicEmbeddings):
        logger.info("Skipping embedding warmup — deterministic embeddings in use.")
        return
    try:
        await embeddings.aembed_query("warmup")
    except Exception:
        logger.warning("Embedding warmup failed; will retry on demand.", exc_info=True)
