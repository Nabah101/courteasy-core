import asyncio
from types import SimpleNamespace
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
        actor = SimpleNamespace(id=user.id, is_admin=user.is_admin)
        app.dependency_overrides[current_user] = lambda: actor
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


@pytest.mark.parametrize("attempt", range(5))
async def test_concurrent_requests(migrated, attempt):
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


async def test_quota_participation_and_cancellation(client, db, act_as):
    users, courts = await seed(db)
    act_as(users[0])
    start = tomorrow()
    body = dict(payload(courts[0], start), mode="doppel", minutes=120,
                partners=[users[1].id, None, None])
    created = await client.post("/bookings", json=body)
    assert created.status_code == 201
    act_as(users[1])
    assert (await client.get("/bookings")).json()[0]["players"] == [
        "Test 0", "Test 1", "Gast", "Gast"
    ]
    assert (await client.get("/bookings?all_members=true")).status_code == 403
    assert (await client.post("/bookings", json=payload(courts[1], start))).status_code == 409
    later = payload(courts[1], start + timedelta(hours=2))
    assert "Kontingent" in (await client.post("/bookings", json=later)).json()["detail"]
    assert (await client.delete(f"/bookings/{created.json()['id']}")).status_code == 204
    assert (await client.post("/bookings", json=payload(courts[0], start))).status_code == 201


async def test_limits_and_permissions(client, db, act_as):
    users, courts = await seed(db)
    act_as(users[0])
    body = payload(courts[0], tomorrow())
    for change in (dict(minutes=90), dict(mode="einzel"), dict(partners=[users[0].id]),
                   dict(start=(tomorrow() + timedelta(days=14)).isoformat())):
        assert (await client.post("/bookings", json=body | change)).status_code == 400
    assert (await client.post("/courts", json={"name": "Neu"})).status_code == 403
    assert (await client.get("/members?q=Te")).json() == [{"name": "Test 1", "id": users[1].id}]
    assert (await client.get("/members?q=%25%25")).json() == []
    result = await client.post("/bookings", json=body)
    act_as(users[1])
    assert (await client.delete(f"/bookings/{result.json()['id']}")).status_code == 404
    users[1].is_admin = True
    act_as(users[1])
    edit = {"active": False, "name": "Neu"}
    assert (await client.patch(f"/courts/{courts[0].id}", json=edit)).status_code == 409
    assert (await client.post("/courts", json={"name": "Neu"})).status_code == 201
    assert (await client.delete(f"/bookings/{result.json()['id']}")).status_code == 204


async def test_dst_slots(client, db, act_as):
    users, _ = await seed(db)
    act_as(users[0])
    for day, expected in (("2026-03-29", 46), ("2026-10-25", 50)):
        assert len((await client.get(f"/slots?day={day}")).json()) == expected
