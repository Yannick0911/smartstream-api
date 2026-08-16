"""Seed demo data into PostgreSQL for SQLAdmin back-office visual testing."""

import asyncio

from sqlalchemy import select

from src.core.database import Base, async_session_maker, engine
from src.models.db_models import AuditLog, Client, TimemarkOverride


async def seed():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session_maker() as session:
        res = await session.execute(select(Client))
        existing_clients = res.scalars().all()
        if not existing_clients:
            client1 = Client(api_key="sk_live_demo_enterprise_999", is_active=True, plan="enterprise")
            client2 = Client(api_key="sk_live_demo_growth_888", is_active=True, plan="growth")
            client3 = Client(api_key="sk_live_demo_inactive_777", is_active=False, plan="free")
            session.add_all([client1, client2, client3])
            await session.flush()

            audit1 = AuditLog(
                client_id=client1.id,
                video_url="https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/BigBuckBunny.mp4",
                origin_domain="app.streamingplatform.com",
            )
            audit2 = AuditLog(
                client_id=client2.id,
                video_url="https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ElephantsDream.mp4",
                origin_domain="dev.clientstudio.io",
            )
            session.add_all([audit1, audit2])

            override1 = TimemarkOverride(
                video_id="video_bbb_001",
                intro_start=15.0,
                intro_end=90.0,
                outro_start=3200.0,
                outro_end=3310.0,
            )
            session.add(override1)
            await session.commit()
            print("Successfully seeded demo data into PostgreSQL!")
        else:
            print("Database already contains data.")


if __name__ == "__main__":
    asyncio.run(seed())
