"""Async database initialization supporting both SQLite and Supabase PostgreSQL."""

from __future__ import annotations

import ssl
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from bot.models import Base


def normalize_database_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Convert standard Postgres / Supabase URLs for asyncpg and return connect_args."""
    url = raw_url.strip()
    connect_args: dict[str, Any] = {}

    if url.startswith("sqlite"):
        if url.startswith("sqlite:///") and not url.startswith("sqlite+aiosqlite:///"):
            url = url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
        # Ensure parent directory exists for file-based SQLite
        parsed = urlparse(url)
        if parsed.path and parsed.path not in ("/:memory:", ""):
            db_path = Path(parsed.path.lstrip("/")) if not url.startswith("sqlite+aiosqlite:////") else Path(parsed.path)
            if db_path.parent and str(db_path.parent) not in (".", ""):
                db_path.parent.mkdir(parents=True, exist_ok=True)
        return url, connect_args

    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

    if url.startswith("postgresql+asyncpg://"):
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        sslmode_values = query.pop("sslmode", None)
        # Remove pgbouncer-specific query params unsupported by asyncpg
        query.pop("pgbouncer", None)
        new_query = urlencode(query, doseq=True)
        url = urlunparse(parsed._replace(query=new_query))

        # Supabase Transaction Pooler (Supavisor) requires disabling prepared statement cache
        connect_args["statement_cache_size"] = 0

        if sslmode_values and sslmode_values[0].lower() in ("require", "verify-ca", "verify-full"):
            ctx = ssl.create_default_context()
            if sslmode_values[0].lower() == "require":
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            connect_args["ssl"] = ctx

    return url, connect_args


def create_engine_and_sessionmaker(
    raw_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    url, connect_args = normalize_database_url(raw_url)
    engine_kwargs: dict[str, Any] = {
        "pool_pre_ping": True,
        "connect_args": connect_args,
    }
    if not url.startswith("sqlite"):
        engine_kwargs["pool_size"] = 5
        engine_kwargs["max_overflow"] = 5

    engine = create_async_engine(url, **engine_kwargs)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, session_factory


async def init_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
