from __future__ import annotations

import asyncio
import logging
import traceback
import urllib.parse
import urllib.request
from contextlib import asynccontextmanager

import mlflow
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .admin import (
    handoff_router,
    kb_router,
    threads_router,
    unanswered_router,
)
from .admin import seed_kb as _seed_kb
from .auth import router as auth_router
from .chat import close_cache, get_phrase_embeddings, init_cache, init_mcp_client
from .chat import router as chat_router
from .config import settings
from .db import dispose_engine, get_session_factory
from .providers import warmup_embeddings

logger = logging.getLogger("uvicorn.error")


def _mlflow_reachable(uri: str) -> bool:
    parsed = urllib.parse.urlparse(uri)
    if parsed.scheme not in {"http", "https"}:
        return True
    try:
        with urllib.request.urlopen(f"{uri.rstrip('/')}/health", timeout=2) as response:
            return response.status < 500
    except Exception:
        return False


async def _init_mlflow() -> None:
    uri = settings.mlflow_tracking_uri
    if not uri:
        mlflow.tracing.disable()
        return
    try:
        if not await asyncio.to_thread(_mlflow_reachable, uri):
            raise RuntimeError(f"MLflow is not reachable at {uri}")
        await asyncio.to_thread(mlflow.set_tracking_uri, uri)
        await asyncio.to_thread(mlflow.set_experiment, settings.mlflow_experiment_name)
    except Exception:
        logger.warning("MLflow unavailable; tracing disabled", exc_info=True)
        mlflow.tracing.disable()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _init_mlflow()

    async with get_session_factory()() as session:
        await _seed_kb(session)

    await get_phrase_embeddings()
    await warmup_embeddings()
    init_cache(settings.redis_url)
    init_mcp_client(settings.mcp_url)

    yield

    await close_cache()
    await dispose_engine()


app = FastAPI(
    title="AI Support Agent — Mission",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(chat_router, tags=["chat"])
app.include_router(unanswered_router, prefix="/admin/unanswered", tags=["admin"])
app.include_router(kb_router, prefix="/admin/kb", tags=["admin"])
app.include_router(handoff_router, prefix="/admin/handoffs", tags=["admin"])
app.include_router(threads_router, prefix="/admin/threads", tags=["admin"])


@app.exception_handler(Exception)
async def log_unhandled_exceptions(request, exc):
    logger.error(
        "Unhandled on %s %s:\n%s",
        request.method,
        request.url.path,
        traceback.format_exc(),
    )
    return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})


@app.get("/health")
async def health():
    return {"status": "ok"}
