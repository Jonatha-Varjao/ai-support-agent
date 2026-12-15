from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer

REPO_ROOT = Path(__file__).resolve().parents[3]

os.environ.update({
    "LLM_PROVIDER": "deterministic",
    "JWT_SECRET": "test-secret-key-must-be-32bytes!",
    "ADMIN_EMAIL": "admin@admin.com",
    "WEB_ORIGIN": "http://localhost:5173",
    "MLFLOW_TRACKING_URI": "",
    "REDIS_URL": "",
    "COMPANY_WEBSITE_URL": "",
})


def alembic_config(database_url: str):
    from alembic.config import Config

    config = Config(str(REPO_ROOT / "apps" / "api" / "alembic.ini"))
    config.attributes["database_url"] = database_url
    config.attributes["skip_logging"] = True
    return config


async def run_alembic(action: str, *args, database_url: str) -> None:
    from alembic import command

    config = alembic_config(database_url)
    await asyncio.to_thread(getattr(command, action), config, *args)


@pytest.fixture(scope="session")
def postgres_url():
    with PostgresContainer(
        "pgvector/pgvector:pg18",
        username="aiagent",
        password="aiagent",
        dbname="aiagent",
        driver="asyncpg",
    ) as postgres:
        yield postgres.get_connection_url()


@pytest.fixture(scope="session")
def redis_url():
    with RedisContainer("redis/redis-stack-server:7.4.0-v8") as redis:
        yield f"redis://{redis.get_container_host_ip()}:{redis.get_exposed_port(6379)}/0"


class _FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = (
            b"<!doctype html><html><head><title>Fixture</title></head>"
            b"<body><h1>Fixture Page</h1><p>MCP-FIXTURE-MARKER</p></body></html>"
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


@pytest.fixture(scope="session")
def fixture_site_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/page"
    finally:
        server.shutdown()
        server.server_close()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def mcp_url():
    port = _free_port()
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "services" / "mcp" / "src")}
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "mcp_server.server:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    deadline = time.time() + 30
    while time.time() < deadline:
        if process.poll() is not None:
            output = process.stdout.read().decode(errors="replace") if process.stdout else ""
            raise RuntimeError(f"MCP server exited early:\n{output}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                break
        except OSError:
            time.sleep(0.2)
    else:
        process.kill()
        output = process.stdout.read().decode(errors="replace") if process.stdout else ""
        raise RuntimeError(f"MCP server did not start in time:\n{output}")
    try:
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


@pytest_asyncio.fixture(scope="session")
async def client(postgres_url: str, redis_url: str, mcp_url: str):
    from src.app.config import settings
    from src.app.db import dispose_engine

    settings.database_url = postgres_url
    settings.redis_url = redis_url
    settings.mcp_url = mcp_url
    settings.llm_provider = "deterministic"
    settings.mlflow_tracking_uri = ""
    await dispose_engine()
    await run_alembic("upgrade", "head", database_url=postgres_url)

    from src.app.main import app

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac


@pytest_asyncio.fixture(autouse=True)
async def clean_state(client: AsyncClient):
    from redis.asyncio import Redis
    from sqlalchemy import text
    from src.app.chat import close_cache, init_cache
    from src.app.config import settings
    from src.app.db import get_engine

    client.cookies.clear()
    async with get_engine().begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE TABLE messages, unanswered_questions, human_requests, "
                "threads, users, kb_entries CASCADE"
            )
        )
    await close_cache()
    redis = Redis.from_url(settings.redis_url)
    try:
        await redis.flushall()
    finally:
        await redis.aclose()
    init_cache(settings.redis_url)
    yield


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient):
    response = await client.post("/auth/login", json={"email": "user@test.com"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def admin_headers(client: AsyncClient):
    response = await client.post("/auth/login", json={"email": "admin@admin.com"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}
