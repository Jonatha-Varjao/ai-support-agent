from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.conftest import run_alembic


async def _table_names(engine) -> set[str]:
    async with engine.connect() as connection:
        result = await connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        )
        return set(result.scalars().all())


async def test_alembic_upgrade_downgrade_and_drift_check(postgres_url: str):
    base_url = make_url(postgres_url)
    admin_url = base_url.set(database="postgres")
    database_name = f"migration_test_{uuid.uuid4().hex[:8]}"
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    target_url = base_url.set(database=database_name).render_as_string(hide_password=False)
    target_engine = create_async_engine(target_url)

    async with admin_engine.connect() as connection:
        await connection.execute(text(f'CREATE DATABASE "{database_name}"'))
    try:
        await run_alembic("upgrade", "head", database_url=target_url)
        tables = await _table_names(target_engine)
        assert {
            "users",
            "threads",
            "messages",
            "kb_entries",
            "unanswered_questions",
            "human_requests",
            "alembic_version",
        } <= tables
        await run_alembic("check", database_url=target_url)

        await run_alembic("downgrade", "base", database_url=target_url)
        tables_after_downgrade = await _table_names(target_engine)
        assert "users" not in tables_after_downgrade
        assert "kb_entries" not in tables_after_downgrade

        await run_alembic("upgrade", "head", database_url=target_url)
        assert "users" in await _table_names(target_engine)
    finally:
        await target_engine.dispose()
        async with admin_engine.connect() as connection:
            await connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :name AND pid <> pg_backend_pid()"
                ),
                {"name": database_name},
            )
            await connection.execute(text(f'DROP DATABASE IF EXISTS "{database_name}"'))
        await admin_engine.dispose()
