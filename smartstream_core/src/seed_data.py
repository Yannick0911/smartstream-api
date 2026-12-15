"""Seed demo data for local back-office testing (run after `alembic upgrade head`)."""

import asyncio
import secrets

from src.core.database import async_session_maker
from src.core.security import hash_api_key
from src.models.db_models import AuditLog, Client, TimemarkOverride


async def seed() -> None:
    api_key = f"ss_live_{secrets.token_urlsafe(32)}"
    async with async_session_maker() as session:
        client = Client(
            api_key_hash=hash_api_key(api_key),
            key_prefix=api_key[:12],
            plan="growth",
            webhook_secret=secrets.token_urlsafe(32),
        )
        session.add(client)
        await session.flush()
        session.add(AuditLog(client_id=client.id, video_url="https://example.com/ep1.m3u8", origin_domain="demo"))
        session.add(
            TimemarkOverride(
                client_id=client.id,
                video_id="demo_ep1",
                intro_start=15.0,
                intro_end=90.0,
                outro_start=1320.0,
                outro_end=1380.0,
            )
        )
        await session.commit()
    print(f"Seeded client {client.id}. API key (shown once): {api_key}")


if __name__ == "__main__":
    asyncio.run(seed())
