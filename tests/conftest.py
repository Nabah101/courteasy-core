import os
import secrets

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url

test_url = os.environ.get("TEST_DATABASE_URL")
if test_url and make_url(test_url).database != "core_test":
    raise RuntimeError("Use a dedicated core_test database.")
os.environ.update(
    DATABASE_URL=test_url or "postgresql+asyncpg://localhost/core_test",
    SECRET_KEY=secrets.token_hex(32),
    COOKIE_SECURE="true",
)


@pytest.fixture
async def db():
    if not test_url:
        pytest.fail("Set TEST_DATABASE_URL and migrate core_test first.")
    from app.api.auth import session
    from app.core.security import RateLimit
    from app.db.session import engine, sessions
    from app.main import app

    for limiter in RateLimit._instanzen:
        limiter.leeren()
    async with engine.connect() as connection:
        transaction = await connection.begin()
        async with sessions(bind=connection, join_transaction_mode="create_savepoint") as unit:
            async def override():
                yield unit

            app.dependency_overrides[session] = override
            try:
                yield unit
            finally:
                app.dependency_overrides.pop(session)
        await transaction.rollback()
    await engine.dispose()


@pytest.fixture
async def client(db):
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as api:
        yield api
