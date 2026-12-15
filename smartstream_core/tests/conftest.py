"""Shared fixtures: in-memory database, offline DNS, mocked queue."""

import os

os.environ["ENVIRONMENT"] = "test"
os.environ["ADMIN_PASSWORD"] = ""  # a developer .env must not leak into the tests

import secrets
import socket
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from src.core import database
from src.core.database import Base
from src.core.limiter import limiter
from src.core.security import hash_api_key
from src.main import app
from src.models.db_models import Client

FAKE_DNS = {"example.com": "93.184.215.14", "cdn.example.com": "93.184.215.15", "internal.test": "10.0.0.7"}
_real_getaddrinfo = socket.getaddrinfo


def _fake_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    """Known names resolve from the table, IP literals stay literal, anything else fails: no network."""
    if host in FAKE_DNS:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (FAKE_DNS[host], port))]
    return _real_getaddrinfo(host, port, family, type, proto, socket.AI_NUMERICHOST)


@pytest.fixture(autouse=True)
def offline_dns(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    limiter.enabled = False
    limiter.reset()


@pytest.fixture
async def session_maker(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    monkeypatch.setattr(database, "async_session_maker", maker)
    monkeypatch.setattr("src.workers.tasks.async_session_maker", maker)

    async def _session():
        async with maker() as session:
            yield session

    app.dependency_overrides[database.get_async_session] = _session
    yield maker
    app.dependency_overrides.clear()
    await engine.dispose()


async def make_client(maker, plan: str = "free", hours_used: float = 0.0) -> tuple[Client, str]:
    key = f"ss_live_{secrets.token_urlsafe(32)}"
    async with maker() as session:
        client = Client(
            api_key_hash=hash_api_key(key),
            key_prefix=key[:12],
            plan=plan,
            hours_used=hours_used,
            webhook_secret="whsec_test",
        )
        session.add(client)
        await session.commit()
    return client, key


@pytest.fixture
def redis_pool():
    pool = AsyncMock()
    pool.enqueue_job.return_value = MagicMock(job_id="job_1")
    return pool


@pytest.fixture
def api(redis_pool):
    app.state.redis_pool = redis_pool  # pre-set so the lifespan never dials a real Redis
    with TestClient(app) as client:
        yield client
