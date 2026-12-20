from secrets import token_urlsafe

import pytest
from sqlalchemy import select

from app.models import Court, User
from app.seed import bootstrap


async def test_bootstrap_only_once(db):
    admin, member = token_urlsafe(), token_urlsafe()
    assert await bootstrap(db, admin, member)
    assert not await bootstrap(db, token_urlsafe(), token_urlsafe())
    users = (await db.scalars(select(User))).all()
    assert len(users) == 3
    assert sum(user.is_admin for user in users) == 1
    assert all(user.email.endswith("@example.org") and user.is_active for user in users)
    assert len((await db.scalars(select(Court))).all()) == 3


async def test_seed_rejects_shared_password(db):
    password = token_urlsafe()
    with pytest.raises(ValueError):
        await bootstrap(db, password, password)
    assert await db.scalar(select(User.id)) is None
