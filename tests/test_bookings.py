import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.auth import current_user
from app.db.session import session
from app.main import app
from app.models import Booking, Court, User


def tomorrow():
    return (datetime.now(UTC) + timedelta(days=1)).replace(
        hour=12, minute=0, second=0, microsecond=0
    )


async def seed(db):
    users = [User(name=f"Test {i}", email=f"player{i}@example.org",
                  hashed_password="!", is_active=True) for i in range(2)]
    courts = [Court(name=f"Platz {i}") for i in (1, 2)]
    db.add_all(users + courts)
    await db.commit()
    return users, courts


def payload(court, start):
    return dict(court_id=court.id, start=start.isoformat(), minutes=60, mode="solo")


async def test_exclusion_constraint(db):
    users, courts = await seed(db)
    start = tomorrow()

    def booking(offset):
        return Booking(court_id=courts[0].id, owner_id=users[0].id, mode="solo",
                       start=start + timedelta(minutes=offset),
                       end_time=start + timedelta(minutes=offset + 60))

    db.add_all([booking(0), booking(60)])
    await db.commit()
    db.add(booking(30))
    with pytest.raises(IntegrityError) as error:
        await db.commit()
    assert error.value.orig.sqlstate == "23P01"
    assert "no_overlap_confirmed" in str(error.value.orig)
    await db.rollback()


@pytest.fixture
def act_as():
    def switch(user):
        app.dependency_overrides[current_user] = lambda: user
    yield switch
    app.dependency_overrides.pop(current_user, None)


async def test_api_overlap_and_adjacent(client, db, act_as):
    users, courts = await seed(db)
    start = tomorrow()
    act_as(users[0])
    assert (await client.post("/bookings", json=payload(courts[0], start))).status_code == 201
    act_as(users[1])
    adjacent = payload(courts[0], start + timedelta(hours=1))
    clash = payload(courts[0], start + timedelta(minutes=30))
    response = await client.post("/bookings", json=clash)
    assert response.status_code == 409
    assert response.json()["detail"] == "Dieser Platz ist bereits belegt."
    assert (await client.post("/bookings", json=adjacent)).status_code == 201


@pytest.fixture
def migrated(empty_database):
    command.upgrade(Config("alembic.ini"), "head")
    return empty_database


async def test_concurrent_requests(migrated):
    engine = create_async_engine(migrated)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        users, courts = await seed(db)
    gate = asyncio.Barrier(2)
    connections = set()

    async def independent_session():
        async with factory() as unit:
            connections.add(await unit.scalar(text("select pg_backend_pid()")))
            await asyncio.wait_for(gate.wait(), timeout=5)
            yield unit

    from fastapi import Header

    async def player(index: int = Header()):
        return users[index]

    app.dependency_overrides.update({session: independent_session, current_user: player})
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as api:
            body = payload(courts[0], tomorrow())
            results = await asyncio.gather(*[
                api.post("/bookings", json=body, headers={"index": str(i)}) for i in (0, 1)
            ])
        assert len(connections) == 2
        assert sorted(r.status_code for r in results) == [201, 409]
        async with factory() as db:
            assert await db.scalar(select(func.count()).select_from(Booking)) == 1
    finally:
        app.dependency_overrides.pop(session)
        app.dependency_overrides.pop(current_user)
        await engine.dispose()
